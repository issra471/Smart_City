"""Point d'entrée unique vers les IA du module Transport.

- Groq (modèle de texte) : dialogue, appels de fonctions, rédaction, réponses JSON.
- Gemini : analyse de photos et embeddings (vecteurs) du RAG.

Le reste de l'application n'importe jamais groq ni google.genai directement : changer de fournisseur
ou de modèle se fait ici et dans settings.IA.
"""
import json
import logging
from functools import cache

import truststore
from django.conf import settings

log = logging.getLogger(__name__)

# Le réseau inspecte le HTTPS avec son propre certificat, que Windows connaît mais pas Python.
# On fait vérifier les certificats par Windows : la vérification reste active.
truststore.inject_into_ssl()


class IAIndisponible(Exception):
    """L'IA n'a pas pu répondre (clé absente, quota gratuit atteint, réseau). Le message s'affiche tel quel."""


def _cfg(cle):
    return settings.IA.get(cle, "")


@cache
def _groq():
    if not _cfg("GROQ_API_KEY"):
        raise IAIndisponible("L'assistant IA n'est pas configuré (clé Groq manquante).")
    from groq import Groq

    return Groq(api_key=_cfg("GROQ_API_KEY"), timeout=60, max_retries=2)


@cache
def _gemini():
    if not _cfg("GEMINI_API_KEY"):
        raise IAIndisponible("L'analyse IA n'est pas configurée (clé Gemini manquante).")
    from google import genai
    from google.genai import types

    # 30 s au plus par requête (en ms), sans relance automatique : si un modèle est surchargé,
    # on passe tout de suite au modèle suivant au lieu de bloquer l'assistant.
    return genai.Client(api_key=_cfg("GEMINI_API_KEY"), http_options=types.HttpOptions(timeout=30_000, retry_options=types.HttpRetryOptions(attempts=1)))


def _erreur(fournisseur, exc):
    """Traduit une erreur technique en message compréhensible par le citoyen ou l'admin."""
    nom = type(exc).__name__
    log.warning("IA %s : %s", fournisseur, nom, exc_info=exc)
    if "RateLimit" in nom or "429" in str(exc) or "RESOURCE_EXHAUSTED" in str(exc):
        return IAIndisponible("L'assistant est très sollicité. Réessayez dans une minute.")
    if "Connection" in nom or "Timeout" in nom:
        return IAIndisponible("L'IA est injoignable (connexion Internet). Réessayez plus tard.")
    return IAIndisponible("L'IA n'a pas pu répondre. Réessayez plus tard.")


# ------------------------------------------------------------------ Texte : Groq, puis secours
#
# Groq gratuit limite chaque modèle (100 requêtes par jour, 8 000 tokens par minute). On essaie donc plusieurs
# modèles Groq, chacun avec son propre quota ; si tous sont épuisés, Gemini prend le relais. Un modèle épuisé
# est mis de côté jusqu'à la fin de son attente (en-tête retry-after), pour ne pas le réessayer pour rien.


class _QuotaEpuise(Exception):
    def __init__(self, attente):
        super().__init__(attente)
        self.attente = attente  # secondes avant qu'un modèle redevienne disponible


def _modeles_texte():
    return [m.strip() for m in _cfg("MODELES_TEXTE").split(",") if m.strip()]


def _cle_pause(modele):
    return f"ia:pause:{modele}"


def _attente(exc, defaut=60):
    try:
        return max(1, int(float(exc.response.headers.get("retry-after", defaut))))
    except (AttributeError, TypeError, ValueError):
        return defaut


def _completion(messages, **kwargs):
    """Requête Groq sur le premier modèle qui a encore du quota. Lève _QuotaEpuise si aucun n'en a."""
    from django.core.cache import cache
    from groq import RateLimitError

    client, attentes = _groq(), []
    for modele in _modeles_texte():
        if (reste := cache.get(_cle_pause(modele))) is not None:
            attentes.append(reste)
            continue
        try:
            return client.chat.completions.create(model=modele, messages=messages, **kwargs)
        except RateLimitError as exc:
            attente = _attente(exc)
            log.info("IA Groq : %s épuisé pour %s s, modèle suivant", modele, attente)
            cache.set(_cle_pause(modele), attente, attente)
            attentes.append(attente)
        except Exception as exc:  # erreurs du SDK Groq : réseau, requête refusée
            raise _erreur("Groq", exc) from exc
    raise _QuotaEpuise(min(attentes, default=60))


def _message_quota(attente):
    minutes = max(1, round(attente / 60))
    return IAIndisponible(f"L'assistant est très sollicité aujourd'hui. Il revient dans {minutes} minute{'s' if minutes > 1 else ''}.")


def _gemini_generer(contents, config, premier=None):
    """Requête Gemini sur le premier modèle de secours disponible (quota 429, modèle retiré 404, panne 5xx ou délai dépassé : modèle suivant)."""
    from django.core.cache import cache
    from google.genai import errors

    attentes = []
    modeles = [m.strip() for m in _cfg("MODELES_SECOURS").split(",") if m.strip()]
    if premier:  # modèle préféré pour cette tâche (ex. images), les modèles de secours ensuite
        modeles = [premier, *(m for m in modeles if m != premier)]
    for modele in modeles:
        if (reste := cache.get(_cle_pause(modele))) is not None:
            attentes.append(reste)
            continue
        try:
            return _gemini().models.generate_content(model=modele, contents=contents, config=config)
        except errors.APIError as exc:
            if exc.code not in (404, 429) and not (exc.code or 0) >= 500:  # 404 : modèle retiré par Google
                raise _erreur("Gemini", exc) from exc
            attente = {404: 86_400, 429: 60}.get(exc.code, 20)  # panne ou surcharge passagère (5xx) : on réessaiera vite ce modèle
            log.info("IA Gemini : %s indisponible (%s), modèle suivant", modele, exc.code)
            cache.set(_cle_pause(modele), attente, attente)
            attentes.append(attente)
        except Exception as exc:  # réseau ou délai dépassé : modèle suivant
            log.info("IA Gemini : %s injoignable (%s), modèle suivant", modele, type(exc).__name__)
            attentes.append(20)
    raise _QuotaEpuise(min(attentes, default=60))


def _gemini_simple(systeme, demande, temperature, json_attendu=False):
    from google.genai import types

    config = types.GenerateContentConfig(system_instruction=systeme, temperature=temperature, response_mime_type="application/json" if json_attendu else None)
    return (_gemini_generer(demande, config).text or "").strip()


def generer_texte(systeme, demande, temperature=0.4):
    """Une consigne système + une demande -> un texte rédigé."""
    try:
        r = _completion([{"role": "system", "content": systeme}, {"role": "user", "content": demande}], temperature=temperature)
        return (r.choices[0].message.content or "").strip()
    except _QuotaEpuise:
        pass
    try:
        return _gemini_simple(systeme, demande, temperature)
    except _QuotaEpuise as exc:
        raise _message_quota(exc.attente) from exc


def generer_json(systeme, demande, temperature=0.2):
    """Comme generer_texte, mais la réponse est un objet JSON (décrire les clés attendues dans la consigne)."""
    systeme += "\nRéponds uniquement par un objet JSON valide."
    try:
        r = _completion([{"role": "system", "content": systeme}, {"role": "user", "content": demande}], temperature=temperature, response_format={"type": "json_object"})
        texte = r.choices[0].message.content
    except _QuotaEpuise:
        try:
            texte = _gemini_simple(systeme, demande, temperature, json_attendu=True)
        except _QuotaEpuise as exc:
            raise _message_quota(exc.attente) from exc
    try:
        return json.loads(texte or "{}")
    except json.JSONDecodeError as exc:
        raise IAIndisponible("L'IA a renvoyé une réponse illisible. Réessayez.") from exc


def discuter(messages, outils, max_tours=6):
    """Dialogue avec appels de fonctions.

    messages : historique [{"role": "system"|"user"|"assistant", "content": "..."}].
    outils   : {nom: (description, schéma JSON des paramètres, fonction python(**params) -> dict)}.
    Le modèle choisit les fonctions à appeler ; on les exécute et on lui renvoie les résultats,
    jusqu'à sa réponse finale. Renvoie (texte final, [résultats des fonctions appelées]).
    Groq d'abord (plusieurs modèles), Gemini si tous les quotas Groq sont épuisés.
    """
    try:
        return _discuter_groq(messages, outils, max_tours)
    except _QuotaEpuise:
        pass
    try:
        return _discuter_gemini(messages, outils, max_tours)
    except _QuotaEpuise as exc:
        raise _message_quota(exc.attente) from exc


def _discuter_groq(messages, outils, max_tours):
    definitions = [
        {"type": "function", "function": {"name": nom, "description": desc, "parameters": schema}}
        for nom, (desc, schema, _) in outils.items()
    ]
    messages = list(messages)
    appels = []
    for _ in range(max_tours):
        r = _completion(messages, tools=definitions, tool_choice="auto", temperature=0.2)
        m = r.choices[0].message
        if not m.tool_calls:
            return (m.content or "").strip(), appels
        messages.append({
            "role": "assistant",
            "content": m.content or "",
            "tool_calls": [{"id": t.id, "type": "function", "function": {"name": t.function.name, "arguments": t.function.arguments}} for t in m.tool_calls],
        })
        for t in m.tool_calls:
            resultat = _executer(outils, t.function.name, t.function.arguments)
            appels.append({"outil": t.function.name, "resultat": resultat})
            messages.append({"role": "tool", "tool_call_id": t.id, "content": json.dumps(resultat, ensure_ascii=False, default=str)})
    raise IAIndisponible("L'assistant n'a pas réussi à conclure. Reformulez votre demande.")


def _discuter_gemini(messages, outils, max_tours):
    """Même dialogue avec appels de fonctions, sur Gemini (format de messages différent)."""
    from google.genai import types

    systeme = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    contents = [
        types.Content(role="user" if m["role"] == "user" else "model", parts=[types.Part.from_text(text=m["content"])])
        for m in messages
        if m["role"] in ("user", "assistant")
    ]
    declarations = [types.FunctionDeclaration(name=nom, description=desc, parameters_json_schema=schema) for nom, (desc, schema, _) in outils.items()]
    config = types.GenerateContentConfig(
        system_instruction=systeme,
        tools=[types.Tool(function_declarations=declarations)],
        temperature=0.2,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )
    appels = []
    for _ in range(max_tours):
        r = _gemini_generer(contents, config)
        demandes = r.function_calls or []
        if not demandes:
            return (r.text or "").strip(), appels
        contents.append(r.candidates[0].content)
        reponses = []
        for d in demandes:
            resultat = _executer(outils, d.name, json.dumps(d.args or {}))
            appels.append({"outil": d.name, "resultat": resultat})
            reponses.append(types.Part.from_function_response(name=d.name, response={"resultat": json.loads(json.dumps(resultat, default=str))}))
        contents.append(types.Content(role="user", parts=reponses))
    raise IAIndisponible("L'assistant n'a pas réussi à conclure. Reformulez votre demande.")


def _executer(outils, nom, arguments):
    if nom not in outils:
        return {"erreur": f"Fonction inconnue : {nom}"}
    try:
        params = json.loads(arguments or "{}")
    except json.JSONDecodeError:
        return {"erreur": "Paramètres illisibles"}
    if not isinstance(params, dict):
        return {"erreur": "Paramètres invalides"}
    try:
        return outils[nom][2](**params)
    except TypeError as exc:  # paramètre manquant ou inattendu : on le dit au modèle pour qu'il corrige
        return {"erreur": f"Paramètres invalides : {exc}"}


# ------------------------------------------------------------------ Images (Gemini)


def analyser_image(image, mime_type, consigne, schema):
    """Analyse une photo et renvoie un dict conforme au schéma JSON donné."""
    from google.genai import types

    try:
        r = _gemini_generer(
            [types.Part.from_bytes(data=image, mime_type=mime_type), consigne],
            types.GenerateContentConfig(response_mime_type="application/json", response_schema=schema, temperature=0.1),
            premier=_cfg("MODELE_IMAGE"),
        )
    except _QuotaEpuise as exc:
        raise _message_quota(exc.attente) from exc
    try:
        return json.loads(r.text or "{}")
    except json.JSONDecodeError as exc:
        raise IAIndisponible("L'analyse de la photo a échoué. Réessayez avec une photo plus nette.") from exc


# ------------------------------------------------------------------ Embeddings (Gemini) pour le RAG

DIMENSION = 768


def embeddings(textes, pour_recherche=False):
    """Vecteurs des textes. pour_recherche=True pour une question, False pour un document de la base."""
    from google.genai import types

    tache = "RETRIEVAL_QUERY" if pour_recherche else "RETRIEVAL_DOCUMENT"
    vecteurs = []
    try:
        for i in range(0, len(textes), 50):  # l'API accepte un nombre limité de textes par appel
            r = _gemini().models.embed_content(
                model=_cfg("MODELE_EMBEDDING"),
                contents=textes[i : i + 50],
                config=types.EmbedContentConfig(task_type=tache, output_dimensionality=DIMENSION),
            )
            vecteurs += [e.values for e in r.embeddings]
    except Exception as exc:  # erreurs de l'API Gemini ou du réseau
        raise _erreur("Gemini", exc) from exc
    return vecteurs


# ------------------------------------------------------------------ Voix (Groq Whisper)

# Phrase d'exemple en français : elle aide Whisper à bien écrire les noms de lieux et de véhicules.
VOCABULAIRE = (
    "Bonjour, je veux réserver un vélo, une trottinette, un scooter électrique ou un bus électrique "
    "depuis la station Kélibia Centre vers Hammam Ghezèze, Menzel Temim, Kélibia Port, La Marsa, Carthage, Gammarth, La Goulette ou Le Lac."
)


def transcrire(audio, nom_fichier, langue="fr"):
    """Message vocal -> texte.

    La langue est imposée (français par défaut) : sur un message court, Whisper la devine mal
    (un « bonjour » prononcé en 4G a été transcrit en islandais). Modèle le plus précis d'abord,
    le modèle rapide en secours si son quota est atteint.
    """
    from groq import RateLimitError

    modeles = [m.strip() for m in (_cfg("MODELE_VOIX") or "whisper-large-v3,whisper-large-v3-turbo").split(",") if m.strip()]
    for i, modele in enumerate(modeles):
        try:
            r = _groq().audio.transcriptions.create(file=(nom_fichier, audio), model=modele, language=langue, prompt=VOCABULAIRE, temperature=0)
            break
        except RateLimitError as exc:
            if i == len(modeles) - 1:
                raise _message_quota(_attente(exc)) from exc
            log.info("IA Groq : %s épuisé, modèle de voix suivant", modele)
        except Exception as exc:  # erreurs du SDK Groq : réseau, format audio refusé
            raise _erreur("Groq", exc) from exc
    return (r.text or "").strip()
