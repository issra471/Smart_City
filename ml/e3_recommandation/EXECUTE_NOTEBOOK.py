"""
EXÉCUTION COMPLÈTE DU NOTEBOOK E3
==================================

Ce script exécute le pipeline complet d'entraînement du modèle de recommandation
et génère tous les résultats (graphiques, métriques, modèle sauvegardé).

Utilisation :
    python EXECUTE_NOTEBOOK.py

Durée : 2-5 minutes
Résultats : Graphiques PNG, modèle PT, métriques console
"""

import os
import sys
import random
import numpy as np
import pandas as pd
from pathlib import Path
from collections import defaultdict
import time

import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader

import matplotlib
matplotlib.use('Agg')  # Backend non-interactif
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score, adjusted_rand_score

# ============================================================================
# CONFIGURATION
# ============================================================================
SEED = 42
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
torch.cuda.manual_seed_all(SEED)

device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"🔧 Device : {device}")
print(f"🔧 SEED fixée à : {SEED}\n")

# ============================================================================
# CHEMINS
# ============================================================================
def find_base_dir():
    notebook_dir = Path.cwd()
    
    if notebook_dir.name == "e3_recommandation":
        return notebook_dir
    
    if (notebook_dir / "e3_recommandation").exists():
        return notebook_dir / "e3_recommandation"
    elif (notebook_dir / "ml" / "e3_recommandation").exists():
        return notebook_dir / "ml" / "e3_recommandation"
    
    for parent in notebook_dir.parents:
        if (parent / "ml" / "e3_recommandation").exists():
            return parent / "ml" / "e3_recommandation"
    
    return None

base_dir = find_base_dir()
if base_dir is None:
    print("❌ Impossible de trouver ml/e3_recommandation")
    sys.exit(1)

data_dir = base_dir / "data"
print(f"📁 Répertoire de base : {base_dir}")
print(f"📁 Répertoire de données : {data_dir}\n")

# Vérifier les fichiers
interactions_file = data_dir / "interactions_synthetiques.csv"
evenements_file = data_dir / "evenements_catalogue.csv"
utilisateurs_file = data_dir / "utilisateurs_synthetiques.csv"

for file_path in [interactions_file, evenements_file, utilisateurs_file]:
    if not file_path.exists():
        print(f"❌ Fichier manquant : {file_path}")
        sys.exit(1)
    print(f"✅ {file_path.name}")

# ============================================================================
# CHARGEMENT DES DONNÉES
# ============================================================================
print("\n📖 Chargement des données...\n")

interactions_df = pd.read_csv(interactions_file)
evenements_df = pd.read_csv(evenements_file)
utilisateurs_df = pd.read_csv(utilisateurs_file)

print(f"✅ Interactions : {len(interactions_df)} lignes")
print(f"✅ Événements : {len(evenements_df)} lignes")
print(f"✅ Utilisateurs : {len(utilisateurs_df)} lignes")

# ============================================================================
# EXPLORATION
# ============================================================================
print("\n" + "="*70)
print("EXPLORATION DES DONNÉES")
print("="*70)

print(f"\nNombre total d'interactions : {len(interactions_df)}")
print(f"Nombre d'utilisateurs uniques : {interactions_df['user_id'].nunique()}")
print(f"Nombre d'événements uniques : {interactions_df['event_id'].nunique()}")

interactions_per_user = interactions_df.groupby('user_id').size()
print(f"\nInteractions par utilisateur :")
print(f"  - Min: {interactions_per_user.min()}, Max: {interactions_per_user.max()}")
print(f"  - Moyenne: {interactions_per_user.mean():.2f}, Médiane: {interactions_per_user.median():.0f}")

# Graphiques d'exploration
fig, axes = plt.subplots(2, 2, figsize=(14, 10))

interactions_per_user.hist(bins=20, ax=axes[0, 0], color='steelblue', edgecolor='black')
axes[0, 0].set_title('Distribution des interactions par utilisateur', fontsize=12, fontweight='bold')
axes[0, 0].set_xlabel('Nombre d\'interactions')
axes[0, 0].set_ylabel('Nombre d\'utilisateurs')
axes[0, 0].grid(alpha=0.3)

interactions_per_item = interactions_df.groupby('event_id').size()
interactions_per_item.hist(bins=30, ax=axes[0, 1], color='coral', edgecolor='black')
axes[0, 1].set_title('Distribution des interactions par événement', fontsize=12, fontweight='bold')
axes[0, 1].set_xlabel('Nombre d\'interactions')
axes[0, 1].set_ylabel('Nombre d\'événements')
axes[0, 1].grid(alpha=0.3)

evenements_df['categorie'].value_counts().plot(kind='barh', ax=axes[1, 0], color='lightgreen', edgecolor='black')
axes[1, 0].set_title('Répartition par catégorie d\'événement', fontsize=12, fontweight='bold')
axes[1, 0].set_xlabel('Nombre d\'événements')
axes[1, 0].grid(alpha=0.3, axis='x')

utilisateurs_df['profil'].value_counts().plot(kind='bar', ax=axes[1, 1], color='skyblue', edgecolor='black')
axes[1, 1].set_title('Répartition des profils utilisateurs', fontsize=12, fontweight='bold')
axes[1, 1].set_xlabel('Profil')
axes[1, 1].set_ylabel('Nombre d\'utilisateurs')
axes[1, 1].grid(alpha=0.3, axis='y')
plt.setp(axes[1, 1].xaxis.get_majorticklabels(), rotation=45, ha='right')

plt.tight_layout()
plt.savefig(base_dir / 'exploration_donnees.png', dpi=100, bbox_inches='tight')
print("\n✅ Graphiques d'exploration sauvegardés")
plt.close()

# ============================================================================
# PRÉPARATION
# ============================================================================
print("\n🔧 Encodage des données...\n")

user2idx = {uid: idx for idx, uid in enumerate(sorted(interactions_df['user_id'].unique()))}
idx2user = {idx: uid for uid, idx in user2idx.items()}

item2idx = {eid: idx for idx, eid in enumerate(sorted(evenements_df['event_id'].unique()))}
idx2item = {idx: eid for eid, idx in item2idx.items()}

cat2idx = {cat: idx for idx, cat in enumerate(sorted(evenements_df['categorie'].unique()))}
idx2cat = {idx: cat for cat, idx in cat2idx.items()}

item2cat = {}
for _, row in evenements_df.iterrows():
    item2cat[row['event_id']] = cat2idx[row['categorie']]

num_users = len(user2idx)
num_items = len(item2idx)
num_cats = len(cat2idx)

print(f"✅ Utilisateurs encodés : {num_users}")
print(f"✅ Événements encodés : {num_items}")
print(f"✅ Catégories encodées : {num_cats}")

interactions_df['user_idx'] = interactions_df['user_id'].map(user2idx)
interactions_df['item_idx'] = interactions_df['event_id'].map(item2idx)

# Split
print("\n🔄 Split train / validation / test...\n")

user_interaction_counts = interactions_df['user_id'].value_counts()
users_for_eval = user_interaction_counts[user_interaction_counts >= 3].index.tolist()

train_indices = []
val_indices = []
test_indices = []

for user_id in interactions_df['user_id'].unique():
    user_interactions = interactions_df[interactions_df['user_id'] == user_id].index.tolist()
    
    if user_id in users_for_eval and len(user_interactions) >= 3:
        test_indices.append(user_interactions[-1])
        val_indices.append(user_interactions[-2])
        train_indices.extend(user_interactions[:-2])
    else:
        train_indices.extend(user_interactions)

train_df = interactions_df.loc[train_indices].reset_index(drop=True)
val_df = interactions_df.loc[val_indices].reset_index(drop=True)
test_df = interactions_df.loc[test_indices].reset_index(drop=True)

print(f"✅ Train : {len(train_df)} ({100*len(train_df)/len(interactions_df):.1f}%)")
print(f"✅ Validation : {len(val_df)} ({100*len(val_df)/len(interactions_df):.1f}%)")
print(f"✅ Test : {len(test_df)} ({100*len(test_df)/len(interactions_df):.1f}%)\n")

# ============================================================================
# MODÈLE
# ============================================================================
class RecoMF(nn.Module):
    def __init__(self, num_users, num_items, num_cats, emb_dim=32, cat_emb_dim=32, dropout=0.2):
        super(RecoMF, self).__init__()
        
        self.user_emb = nn.Embedding(num_users, emb_dim)
        self.item_emb = nn.Embedding(num_items, emb_dim)
        self.cat_emb = nn.Embedding(num_cats, cat_emb_dim)
        
        self.user_bias = nn.Embedding(num_users, 1)
        self.item_bias = nn.Embedding(num_items, 1)
        
        self.dropout = nn.Dropout(dropout)
        
        fusion_dim = emb_dim * 2 + cat_emb_dim
        self.mlp = nn.Sequential(
            nn.Linear(fusion_dim, 64),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(64, 32),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(32, 1)
        )
        
        nn.init.normal_(self.user_emb.weight, mean=0, std=0.01)
        nn.init.normal_(self.item_emb.weight, mean=0, std=0.01)
        nn.init.normal_(self.cat_emb.weight, mean=0, std=0.01)
    
    def forward(self, user_idx, item_idx, cat_idx):
        user_e = self.user_emb(user_idx)
        item_e = self.dropout(self.item_emb(item_idx))
        cat_e = self.cat_emb(cat_idx)
        
        x = torch.cat([user_e, item_e, cat_e], dim=1)
        logits = self.mlp(x)
        
        logits = logits + self.user_bias(user_idx) + self.item_bias(item_idx)
        
        return logits.squeeze(1)

print("✅ Modèle RecoMF défini")

# ============================================================================
# DATASET
# ============================================================================
class RecoDataset(Dataset):
    def __init__(self, df, item2cat, num_items, num_neg=4):
        self.user_idxs = df['user_idx'].values
        self.item_idxs = df['item_idx'].values
        self.weights = df['poids'].values
        self.num_items = num_items
        self.num_neg = num_neg
        
        self.cat_idxs = torch.tensor(
            [item2cat.get(idx2item[int(idx)], 0) for idx in self.item_idxs],
            dtype=torch.long
        )
        
        self.user_items = {}
        for user_idx, item_idx in zip(self.user_idxs, self.item_idxs):
            if user_idx not in self.user_items:
                self.user_items[user_idx] = set()
            self.user_items[user_idx].add(item_idx)
    
    def __len__(self):
        return len(self.user_idxs)
    
    def __getitem__(self, idx):
        user_idx = self.user_idxs[idx]
        item_idx = self.item_idxs[idx]
        cat_idx = self.cat_idxs[idx]
        weight = self.weights[idx]
        
        neg_items = []
        tried = 0
        while len(neg_items) < self.num_neg and tried < 100:
            neg_item = np.random.randint(0, self.num_items)
            if neg_item not in self.user_items.get(user_idx, set()):
                neg_items.append(neg_item)
            tried += 1
        
        while len(neg_items) < self.num_neg:
            neg_items.append(np.random.randint(0, self.num_items))
        
        return {
            'user_idx': torch.tensor(user_idx, dtype=torch.long),
            'item_idx': torch.tensor(item_idx, dtype=torch.long),
            'cat_idx': torch.tensor(cat_idx, dtype=torch.long),
            'neg_items': torch.tensor(neg_items, dtype=torch.long),
            'neg_cats': torch.tensor(
                [item2cat.get(idx2item[ni], 0) for ni in neg_items],
                dtype=torch.long
            ),
            'weight': torch.tensor(weight, dtype=torch.float)
        }

train_dataset = RecoDataset(train_df, item2cat, num_items, 4)
val_dataset = RecoDataset(val_df, item2cat, num_items, 1)
test_dataset = RecoDataset(test_df, item2cat, num_items, 1)

train_loader = DataLoader(train_dataset, batch_size=512, shuffle=True)
val_loader = DataLoader(val_dataset, batch_size=512, shuffle=False)
test_loader = DataLoader(test_dataset, batch_size=512, shuffle=False)

print(f"✅ Datasets créés : Train={len(train_dataset)}, Val={len(val_dataset)}, Test={len(test_dataset)}\n")

# ============================================================================
# MÉTRIQUES
# ============================================================================
def recall_at_k(predictions, k=5):
    recalls = []
    for user_id, items in predictions.items():
        top_k_items = set([item_id for item_id, _ in items[:k]])
        relevant_items = set(interactions_df[interactions_df['user_id'] == user_id]['event_id'].tolist())
        
        if len(relevant_items) > 0:
            recall = len(top_k_items & relevant_items) / len(relevant_items)
            recalls.append(recall)
    
    return np.mean(recalls) if recalls else 0.0

def ndcg_at_k(predictions, k=5):
    ndcgs = []
    for user_id, items in predictions.items():
        top_k = items[:k]
        relevant_items = set(interactions_df[interactions_df['user_id'] == user_id]['event_id'].tolist())
        
        if len(relevant_items) > 0:
            dcg = sum(1.0 / np.log2(idx + 2) for idx, (item_id, _) in enumerate(top_k) if item_id in relevant_items)
            idcg = sum(1.0 / np.log2(idx + 2) for idx in range(min(k, len(relevant_items))))
            ndcg = dcg / idcg if idcg > 0 else 0.0
            ndcgs.append(ndcg)
    
    return np.mean(ndcgs) if ndcgs else 0.0

# ============================================================================
# ENTRAÎNEMENT
# ============================================================================
print("=" * 70)
print("ENTRAÎNEMENT DU MODÈLE")
print("=" * 70 + "\n")

model = RecoMF(num_users, num_items, num_cats).to(device)
optimizer = optim.Adam(model.parameters(), lr=0.01)
loss_fn = nn.BCEWithLogitsLoss(reduction='none')

train_losses = []
val_recalls = []
val_ndcgs = []

best_val_ndcg = -np.inf
best_epoch = -1
patience_counter = 0
start_time = time.time()

for epoch in range(30):
    model.train()
    total_loss = 0.0
    
    for batch in train_loader:
        user_idx = batch['user_idx'].to(device)
        item_idx = batch['item_idx'].to(device)
        cat_idx = batch['cat_idx'].to(device)
        neg_items = batch['neg_items'].to(device)
        neg_cats = batch['neg_cats'].to(device)
        weights = batch['weight'].to(device)
        
        pos_logits = model(user_idx, item_idx, cat_idx)
        
        batch_size = user_idx.shape[0]
        user_idx_exp = user_idx.unsqueeze(1).expand(-1, 4).reshape(-1)
        neg_items_flat = neg_items.reshape(-1)
        neg_cats_flat = neg_cats.reshape(-1)
        neg_logits = model(user_idx_exp, neg_items_flat, neg_cats_flat)
        neg_logits = neg_logits.reshape(batch_size, 4)
        
        pos_loss = loss_fn(pos_logits, torch.ones_like(pos_logits)) * weights.unsqueeze(1)
        neg_loss = loss_fn(neg_logits, torch.zeros_like(neg_logits)).mean(dim=1)
        
        batch_loss = (pos_loss.squeeze(1) + neg_loss).mean()
        
        optimizer.zero_grad()
        batch_loss.backward()
        optimizer.step()
        
        total_loss += batch_loss.item()
    
    avg_loss = total_loss / len(train_loader)
    train_losses.append(avg_loss)
    
    model.eval()
    predictions = defaultdict(list)
    
    with torch.no_grad():
        for batch in val_loader:
            user_idx = batch['user_idx'].to(device)
            item_idx = batch['item_idx'].to(device)
            cat_idx = batch['cat_idx'].to(device)
            
            logits = model(user_idx, item_idx, cat_idx)
            
            for u, i, logit in zip(user_idx.cpu().numpy(), item_idx.cpu().numpy(), logits.cpu().numpy()):
                user_id = idx2user[u]
                item_id = idx2item[i]
                predictions[user_id].append((item_id, logit))
    
    for user_id in predictions:
        predictions[user_id].sort(key=lambda x: x[1], reverse=True)
    
    val_recall = recall_at_k(predictions, k=5)
    val_ndcg = ndcg_at_k(predictions, k=5)
    
    val_recalls.append(val_recall)
    val_ndcgs.append(val_ndcg)
    
    if val_ndcg > best_val_ndcg:
        best_val_ndcg = val_ndcg
        best_epoch = epoch
        patience_counter = 0
    else:
        patience_counter += 1
    
    if (epoch + 1) % 5 == 0 or epoch == 0:
        print(f"Époque {epoch + 1:2d}/30 | Loss: {avg_loss:.4f} | Recall@5: {val_recall:.4f} | NDCG@5: {val_ndcg:.4f}")
    
    if patience_counter >= 5:
        print(f"\n⚠️ Early stopping à l'époque {epoch + 1}")
        break

elapsed_time = time.time() - start_time

print("\n" + "=" * 70)
print(f"✅ Entraînement terminé en {elapsed_time:.2f}s")
print(f"✅ Meilleure époque : {best_epoch + 1}")
print(f"✅ Meilleur NDCG@5 : {best_val_ndcg:.4f}")
print("=" * 70)

# ============================================================================
# COURBES
# ============================================================================
fig, axes = plt.subplots(1, 2, figsize=(14, 5))

axes[0].plot(range(1, len(train_losses) + 1), train_losses, marker='o', linewidth=2, markersize=4, color='steelblue')
axes[0].set_xlabel('Époque', fontsize=11)
axes[0].set_ylabel('Loss', fontsize=11)
axes[0].set_title('Courbe de Perte d\'Entraînement', fontsize=12, fontweight='bold')
axes[0].grid(True, alpha=0.3)

axes[1].plot(range(1, len(val_ndcgs) + 1), val_ndcgs, marker='s', linewidth=2, markersize=4, color='green')
axes[1].axvline(x=best_epoch + 1, color='red', linestyle='--', linewidth=2, label=f'Best (epoch {best_epoch + 1})')
axes[1].set_xlabel('Époque', fontsize=11)
axes[1].set_ylabel('NDCG@5', fontsize=11)
axes[1].set_title('NDCG@5 sur Validation', fontsize=12, fontweight='bold')
axes[1].grid(True, alpha=0.3)
axes[1].legend()

plt.tight_layout()
plt.savefig(base_dir / 'courbes_entrainement.png', dpi=100, bbox_inches='tight')
print("✅ Graphiques d'entraînement sauvegardés\n")
plt.close()

# ============================================================================
# ÉVALUATION
# ============================================================================
print("=" * 70)
print("ÉVALUATION")
print("=" * 70 + "\n")

model.eval()
predictions_reco = defaultdict(list)

with torch.no_grad():
    for batch in test_loader:
        user_idx = batch['user_idx'].to(device)
        item_idx = batch['item_idx'].to(device)
        cat_idx = batch['cat_idx'].to(device)
        
        logits = model(user_idx, item_idx, cat_idx)
        
        for u, i, logit in zip(user_idx.cpu().numpy(), item_idx.cpu().numpy(), logits.cpu().numpy()):
            user_id = idx2user[u]
            item_id = idx2item[i]
            predictions_reco[user_id].append((item_id, logit))

for user_id in predictions_reco:
    predictions_reco[user_id].sort(key=lambda x: x[1], reverse=True)

reco_recall = recall_at_k(predictions_reco, k=5)
reco_ndcg = ndcg_at_k(predictions_reco, k=5)

print(f"✅ RecoMF (Test) :")
print(f"   - Recall@5 : {reco_recall:.4f}")
print(f"   - NDCG@5 : {reco_ndcg:.4f}\n")

# ============================================================================
# BASELINES
# ============================================================================
print("BASELINES\n")

predictions_random = {}
for user_id in test_df['user_id'].unique():
    items = [(i, np.random.random()) for i in range(1, num_items + 1)]
    items.sort(key=lambda x: x[1], reverse=True)
    predictions_random[user_id] = items

random_recall = recall_at_k(predictions_random, k=5)
random_ndcg = ndcg_at_k(predictions_random, k=5)
print(f"✅ Aléatoire : Recall@5={random_recall:.4f}, NDCG@5={random_ndcg:.4f}")

item_popularity = interactions_df['event_id'].value_counts()
predictions_popular = {}
for user_id in test_df['user_id'].unique():
    items = [(i, item_popularity.get(i, 0)) for i in range(1, num_items + 1)]
    items.sort(key=lambda x: x[1], reverse=True)
    predictions_popular[user_id] = items

popular_recall = recall_at_k(predictions_popular, k=5)
popular_ndcg = ndcg_at_k(predictions_popular, k=5)
print(f"✅ Populaires : Recall@5={popular_recall:.4f}, NDCG@5={popular_ndcg:.4f}")

predictions_category = {}
for user_id in test_df['user_id'].unique():
    user_cats = interactions_df[interactions_df['user_id'] == user_id]['event_id'].map(
        lambda x: evenements_df[evenements_df['event_id'] == x]['categorie'].values[0]
    ).unique()
    
    items_same_cat = evenements_df[evenements_df['categorie'].isin(user_cats)]['event_id'].tolist()
    items = []
    for item_id in range(1, num_items + 1):
        score = item_popularity.get(item_id, 0) if item_id in items_same_cat else -1
        items.append((item_id, score))
    
    items.sort(key=lambda x: x[1], reverse=True)
    predictions_category[user_id] = items

category_recall = recall_at_k(predictions_category, k=5)
category_ndcg = ndcg_at_k(predictions_category, k=5)
print(f"✅ Même Catégorie : Recall@5={category_recall:.4f}, NDCG@5={category_ndcg:.4f}\n")

results = pd.DataFrame({
    'Méthode': ['RecoMF', 'Aléatoire', 'Populaires', 'Même Catégorie'],
    'Recall@5': [reco_recall, random_recall, popular_recall, category_recall],
    'NDCG@5': [reco_ndcg, random_ndcg, popular_ndcg, category_ndcg]
})

print("Tableau des résultats :")
print(results.to_string(index=False))

fig, axes = plt.subplots(1, 2, figsize=(14, 5))

colors = ['#1f77b4', '#d62728', '#ff7f0e', '#2ca02c']

axes[0].bar(results['Méthode'], results['Recall@5'], color=colors, alpha=0.7, edgecolor='black', linewidth=1.5)
axes[0].set_ylabel('Recall@5', fontsize=11)
axes[0].set_title('Comparaison Recall@5', fontsize=12, fontweight='bold')
axes[0].grid(alpha=0.3, axis='y')
axes[0].set_ylim([0, max(results['Recall@5']) * 1.1])
for i, v in enumerate(results['Recall@5']):
    axes[0].text(i, v + 0.01, f'{v:.4f}', ha='center', va='bottom', fontsize=9)
plt.setp(axes[0].xaxis.get_majorticklabels(), rotation=15, ha='right')

axes[1].bar(results['Méthode'], results['NDCG@5'], color=colors, alpha=0.7, edgecolor='black', linewidth=1.5)
axes[1].set_ylabel('NDCG@5', fontsize=11)
axes[1].set_title('Comparaison NDCG@5', fontsize=12, fontweight='bold')
axes[1].grid(alpha=0.3, axis='y')
axes[1].set_ylim([0, max(results['NDCG@5']) * 1.1])
for i, v in enumerate(results['NDCG@5']):
    axes[1].text(i, v + 0.01, f'{v:.4f}', ha='center', va='bottom', fontsize=9)
plt.setp(axes[1].xaxis.get_majorticklabels(), rotation=15, ha='right')

plt.tight_layout()
plt.savefig(base_dir / 'comparaison_baselines.png', dpi=100, bbox_inches='tight')
print("\n✅ Graphique de comparaison sauvegardé")
plt.close()

# ============================================================================
# EMBEDDINGS
# ============================================================================
print("\n" + "=" * 70)
print("ANALYSE DES EMBEDDINGS")
print("=" * 70 + "\n")

with torch.no_grad():
    user_embeddings = model.user_emb.weight.cpu().numpy()

user_profiles = {}
for user_id in user2idx.keys():
    user_idx = user2idx[user_id]
    profil_data = utilisateurs_df[utilisateurs_df['user_id'] == user_id]
    if len(profil_data) > 0:
        user_profiles[user_idx] = profil_data['profil'].values[0]
    else:
        user_profiles[user_idx] = 'Unknown'

profile_names = ['sportif', 'écolo', 'culturel', 'famille', 'curieux']
profile_colors = {'sportif': '#FF6B6B', 'écolo': '#51CF66', 'culturel': '#4C6EF5', 'famille': '#FFD93D', 'curieux': '#A78BFA'}

print("🔧 PCA des embeddings utilisateurs...")
pca = PCA(n_components=2)
embeddings_pca = pca.fit_transform(user_embeddings)

print(f"✅ Variance expliquée : {pca.explained_variance_ratio_.sum():.4f}")
print(f"   - PC1 : {pca.explained_variance_ratio_[0]:.4f}")
print(f"   - PC2 : {pca.explained_variance_ratio_[1]:.4f}")

print("\n🔧 t-SNE des embeddings utilisateurs...")
tsne = TSNE(n_components=2, random_state=SEED, n_iter=1000, perplexity=30)
embeddings_tsne = tsne.fit_transform(user_embeddings)
print("✅ t-SNE calculé")

fig, axes = plt.subplots(1, 2, figsize=(16, 6))

for profile in profile_names:
    indices = [idx for idx, prof in user_profiles.items() if prof == profile]
    axes[0].scatter(
        embeddings_pca[indices, 0],
        embeddings_pca[indices, 1],
        label=profile,
        s=100,
        alpha=0.7,
        edgecolors='black',
        linewidth=0.5,
        color=profile_colors[profile]
    )

axes[0].set_xlabel(f'PC1 ({pca.explained_variance_ratio_[0]:.1%})', fontsize=11)
axes[0].set_ylabel(f'PC2 ({pca.explained_variance_ratio_[1]:.1%})', fontsize=11)
axes[0].set_title('PCA des Embeddings Utilisateurs', fontsize=12, fontweight='bold')
axes[0].legend(loc='best')
axes[0].grid(alpha=0.3)

for profile in profile_names:
    indices = [idx for idx, prof in user_profiles.items() if prof == profile]
    axes[1].scatter(
        embeddings_tsne[indices, 0],
        embeddings_tsne[indices, 1],
        label=profile,
        s=100,
        alpha=0.7,
        edgecolors='black',
        linewidth=0.5,
        color=profile_colors[profile]
    )

axes[1].set_xlabel('t-SNE 1', fontsize=11)
axes[1].set_ylabel('t-SNE 2', fontsize=11)
axes[1].set_title('t-SNE des Embeddings Utilisateurs', fontsize=12, fontweight='bold')
axes[1].legend(loc='best')
axes[1].grid(alpha=0.3)

plt.tight_layout()
plt.savefig(base_dir / 'embeddings_visualization.png', dpi=100, bbox_inches='tight')
print("\n✅ Visualisations PCA et t-SNE sauvegardées")
plt.close()

print("\n🔧 K-Means clustering (k=5)...")
kmeans = KMeans(n_clusters=5, random_state=SEED, n_init=10)
cluster_labels = kmeans.fit_predict(user_embeddings)

silhouette = silhouette_score(user_embeddings, cluster_labels)
print(f"✅ Silhouette Score : {silhouette:.4f}")

true_labels = np.array([user_profiles[idx] for idx in range(num_users)])
profile_to_label = {profile: i for i, profile in enumerate(profile_names)}
true_label_indices = np.array([profile_to_label.get(prof, 0) for prof in true_labels])

ari = adjusted_rand_score(true_label_indices, cluster_labels)
print(f"✅ Adjusted Rand Index (vs. vrais profils) : {ari:.4f}")

fig, axes = plt.subplots(1, 2, figsize=(16, 6))

for profile in profile_names:
    indices = [idx for idx, prof in user_profiles.items() if prof == profile]
    axes[0].scatter(
        embeddings_pca[indices, 0],
        embeddings_pca[indices, 1],
        label=profile,
        s=100,
        alpha=0.7,
        edgecolors='black',
        linewidth=0.5,
        color=profile_colors[profile]
    )

axes[0].set_xlabel(f'PC1 ({pca.explained_variance_ratio_[0]:.1%})', fontsize=11)
axes[0].set_ylabel(f'PC2 ({pca.explained_variance_ratio_[1]:.1%})', fontsize=11)
axes[0].set_title('PCA - Vrais Profils', fontsize=12, fontweight='bold')
axes[0].legend(loc='best')
axes[0].grid(alpha=0.3)

scatter_colors = ['#FF6B6B', '#51CF66', '#4C6EF5', '#FFD93D', '#A78BFA']
for cluster_id in range(5):
    indices = np.where(cluster_labels == cluster_id)[0]
    axes[1].scatter(
        embeddings_pca[indices, 0],
        embeddings_pca[indices, 1],
        label=f'Cluster {cluster_id+1}',
        s=100,
        alpha=0.7,
        edgecolors='black',
        linewidth=0.5,
        color=scatter_colors[cluster_id]
    )

centroids_pca = pca.transform(kmeans.cluster_centers_)
axes[1].scatter(
    centroids_pca[:, 0],
    centroids_pca[:, 1],
    marker='*',
    s=500,
    edgecolors='black',
    linewidth=2,
    color='yellow',
    label='Centroïdes'
)

axes[1].set_xlabel(f'PC1 ({pca.explained_variance_ratio_[0]:.1%})', fontsize=11)
axes[1].set_ylabel(f'PC2 ({pca.explained_variance_ratio_[1]:.1%})', fontsize=11)
axes[1].set_title(f'K-Means Clustering (Silhouette={silhouette:.4f}, ARI={ari:.4f})', fontsize=12, fontweight='bold')
axes[1].legend(loc='best')
axes[1].grid(alpha=0.3)

plt.tight_layout()
plt.savefig(base_dir / 'embeddings_kmeans.png', dpi=100, bbox_inches='tight')
print("\n✅ Visualisation K-Means sauvegardée")
plt.close()

# ============================================================================
# RECOMMANDATIONS
# ============================================================================
print("\n" + "=" * 70)
print("EXEMPLES DE RECOMMANDATIONS PERSONNALISÉES")
print("=" * 70 + "\n")

selected_profiles = ['sportif', 'écolo', 'culturel']
selected_users = []

for profile in selected_profiles:
    user_ids = utilisateurs_df[utilisateurs_df['profil'] == profile]['user_id'].tolist()
    if user_ids:
        selected_users.append(user_ids[0])

for user_id in selected_users:
    print("=" * 70)
    
    user_profile = utilisateurs_df[utilisateurs_df['user_id'] == user_id]['profil'].values[0]
    print(f"\n👤 Utilisateur {user_id} | Profil : {user_profile.upper()}")
    
    user_interactions = interactions_df[interactions_df['user_id'] == user_id].head(5)
    print(f"\n📜 Historique d'interactions (5 derniers) :")
    for _, interaction in user_interactions.iterrows():
        event_data = evenements_df[evenements_df['event_id'] == interaction['event_id']]
        if len(event_data) > 0:
            event_title = event_data['titre'].values[0]
            event_cat = event_data['categorie'].values[0]
            interaction_type = "Participation" if interaction['poids'] == 1.0 else "Favori"
            print(f"   - {event_title} [{event_cat}] ({interaction_type})")
    
    if user_id in predictions_reco:
        user_interactions_set = set(interactions_df[interactions_df['user_id'] == user_id]['event_id'].tolist())
        
        recommendations = []
        for event_id, score in predictions_reco[user_id]:
            if event_id not in user_interactions_set:
                recommendations.append((event_id, score))
                if len(recommendations) == 5:
                    break
        
        print(f"\n🎯 Top 5 recommandations personnalisées :")
        for rank, (event_id, score) in enumerate(recommendations, 1):
            event_data = evenements_df[evenements_df['event_id'] == event_id]
            if len(event_data) > 0:
                event_title = event_data['titre'].values[0]
                event_cat = event_data['categorie'].values[0]
                print(f"   {rank}. {event_title} [{event_cat}] (score: {score:.4f})")
    
    print()

# ============================================================================
# SAUVEGARDE
# ============================================================================
print("\n" + "=" * 70)
print("SAUVEGARDE DU MODÈLE")
print("=" * 70 + "\n")

checkpoint = {
    'state_dict': model.state_dict(),
    'hyperparams': {
        'num_users': num_users,
        'num_items': num_items,
        'num_cats': num_cats,
        'emb_dim': 32,
        'cat_emb_dim': 32,
        'dropout': 0.2,
    },
    'mappings': {
        'user2idx': user2idx,
        'idx2user': idx2user,
        'item2idx': item2idx,
        'idx2item': idx2item,
        'cat2idx': cat2idx,
        'idx2cat': idx2cat,
        'item2cat': item2cat,
    },
    'evaluation_metrics': {
        'best_epoch': int(best_epoch),
        'best_val_ndcg': float(best_val_ndcg),
        'test_recall_at_5': float(reco_recall),
        'test_ndcg_at_5': float(reco_ndcg),
    },
    'training_info': {
        'total_epochs': len(train_losses),
        'training_time': float(elapsed_time),
        'seed': SEED,
    }
}

model_path = base_dir / 'reco_model.pt'
torch.save(checkpoint, model_path)
print(f"✅ Modèle sauvegardé : {model_path}")
print(f"   Taille : {model_path.stat().st_size / 1024 / 1024:.2f} MB")

checkpoint_loaded = torch.load(model_path, map_location=device)
print("✅ Modèle rechargé avec succès")

# ============================================================================
# RÉSUMÉ FINAL
# ============================================================================
print("\n" + "=" * 70)
print("RÉSUMÉ FINAL")
print("=" * 70 + "\n")

print("📊 DONNÉES")
print("-" * 70)
print(f"  • Utilisateurs : {num_users}")
print(f"  • Événements : {num_items}")
print(f"  • Interactions : {len(interactions_df)}")
print(f"  • Catégories : {num_cats}")

print("\n⚙️ MODÈLE")
print("-" * 70)
print(f"  • Architecture : RecoMF (Factorisation Matricielle)")
print(f"  • Embedding User : 32D")
print(f"  • Embedding Item : 32D")
print(f"  • Embedding Catégorie : 32D")
print(f"  • Item Dropout : 0.2")
print(f"  • Perte : BCEWithLogitsLoss (pondérée)")
print(f"  • Poids Participation : 1.0")
print(f"  • Poids Favori : 0.5")
print(f"  • Négatifs : 4 par positif")
print(f"  • Optimiseur : Adam (lr=0.01)")
print(f"  • Batch Size : 512")
print(f"  • Max Epochs : 30 (early stopping patience=5)")
print(f"  • SEED : {SEED}")

print("\n📈 ENTRAÎNEMENT")
print("-" * 70)
print(f"  • Durée totale : {elapsed_time:.2f}s")
print(f"  • Epochs complétées : {len(train_losses)}")
print(f"  • Meilleure époque : {best_epoch + 1}")
print(f"  • Meilleur NDCG@5 (validation) : {best_val_ndcg:.4f}")

print("\n🎯 RÉSULTATS (TEST)")
print("-" * 70)
print(f"  RecoMF :")
print(f"    - Recall@5 : {reco_recall:.4f}")
print(f"    - NDCG@5 : {reco_ndcg:.4f}")
print(f"  Aléatoire :")
print(f"    - Recall@5 : {random_recall:.4f}")
print(f"    - NDCG@5 : {random_ndcg:.4f}")
print(f"  Populaires :")
print(f"    - Recall@5 : {popular_recall:.4f}")
print(f"    - NDCG@5 : {popular_ndcg:.4f}")
print(f"  Même Catégorie :")
print(f"    - Recall@5 : {category_recall:.4f}")
print(f"    - NDCG@5 : {category_ndcg:.4f}")

print("\n🧬 EMBEDDINGS")
print("-" * 70)
print(f"  • Silhouette Score : {silhouette:.4f}")
print(f"  • Adjusted Rand Index : {ari:.4f}")
print(f"  • PCA Variance (2 composantes) : {pca.explained_variance_ratio_.sum():.4f}")

print("\n💾 FICHIERS GÉNÉRÉS")
print("-" * 70)
print(f"  ✅ {base_dir / 'reco_model.pt'} ({model_path.stat().st_size / 1024 / 1024:.2f} MB)")
print(f"  ✅ {base_dir / 'exploration_donnees.png'}")
print(f"  ✅ {base_dir / 'courbes_entrainement.png'}")
print(f"  ✅ {base_dir / 'comparaison_baselines.png'}")
print(f"  ✅ {base_dir / 'embeddings_visualization.png'}")
print(f"  ✅ {base_dir / 'embeddings_kmeans.png'}")

print("\n" + "=" * 70)
print("✅ ENTRAÎNEMENT ET ÉVALUATION COMPLÉTÉS AVEC SUCCÈS")
print("=" * 70 + "\n")
