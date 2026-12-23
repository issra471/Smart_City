def build_prompt(action, text, category=""):
    """Construit une instruction locale fidèle au contenu fourni."""
    text = " ".join((text or "").split()).strip()
    category_text = f" Catégorie : {category}." if category else ""
    if action == "description":
        return (
            "Génère une description citoyenne claire à partir de ce titre sans ajouter de fait."
            f"{category_text}\nTitre : {text}"
        )
    actions = {
        "improve": "Améliore la qualité rédactionnelle de cette description citoyenne sans ajouter de fait.",
        "rephrase": "Reformule clairement cette description sans ajouter d'information.",
        "rewrite": "Reformule clairement cette description sans ajouter d'information.",
        "title": "Génère un titre court à partir de cette description.",
        "summarize": "Résume cette description en une phrase sans ajouter d'information.",
        "correct": "Corrige les fautes d'orthographe sans ajouter d'information.",
    }
    instruction = actions.get(action, actions["improve"])
    return f"{instruction}{category_text}\nDescription : {text}"
