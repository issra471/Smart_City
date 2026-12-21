"""
E3 : Entraînement du Modèle de Recommandation d'Événements

Script complet et corrigé pour l'entraînement du modèle de factorisation matricielle.
Prêt pour être exécuté en ligne de commande ou converti en notebook Jupyter.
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

import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score, adjusted_rand_score

# ==================== CONFIGURATION ====================
SEED = 42
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
torch.cuda.manual_seed_all(SEED)

device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"🔧 Device : {device}")
print(f"🔧 SEED fixée à : {SEED}\n")

# ==================== CHEMINS ====================
def find_base_dir():
    """Trouver le répertoire ml/e3_recommandation"""
    notebook_dir = Path.cwd()
    
    if (notebook_dir / "ml" / "e3_recommandation").exists():
        return notebook_dir / "ml" / "e3_recommandation"
    elif (notebook_dir / "e3_recommandation").exists():
        return notebook_dir / "e3_recommandation"
    elif notebook_dir.name == "e3_recommandation":
        return notebook_dir
    else:
        for parent in notebook_dir.parents:
            if (parent / "ml" / "e3_recommandation").exists():
                return parent / "ml" / "e3_recommandation"
    
    raise FileNotFoundError("Impossible de trouver ml/e3_recommandation")

base_dir = find_base_dir()
data_dir = base_dir / "data"

print(f"📁 Répertoire de base : {base_dir}")
print(f"📁 Répertoire de données : {data_dir}\n")

# Vérifier les fichiers
interactions_file = data_dir / "interactions_synthetiques.csv"
evenements_file = data_dir / "evenements_catalogue.csv"
utilisateurs_file = data_dir / "utilisateurs_synthetiques.csv"

for file_path in [interactions_file, evenements_file, utilisateurs_file]:
    if not file_path.exists():
        raise FileNotFoundError(f"❌ Fichier manquant : {file_path}")
    print(f"✅ {file_path.name}")

# ==================== CHARGEMENT DES DONNÉES ====================
print("\n📖 Chargement des données...\n")

interactions_df = pd.read_csv(interactions_file)
evenements_df = pd.read_csv(evenements_file)
utilisateurs_df = pd.read_csv(utilisateurs_file)

print(f"✅ Interactions : {len(interactions_df)} lignes")
print(f"✅ Événements : {len(evenements_df)} lignes")
print(f"✅ Utilisateurs : {len(utilisateurs_df)} lignes")

# Vérifications
assert len(interactions_df.columns) == 4, "❌ Colonnes interactions invalides"
assert len(evenements_df.columns) == 4, "❌ Colonnes événements invalides"
assert len(utilisateurs_df.columns) == 2, "❌ Colonnes utilisateurs invalides"

print("✅ Vérifications passées\n")

# ==================== EXPLORATION ====================
print("=" * 70)
print("EXPLORATION DES DONNÉES")
print("=" * 70)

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
axes[0, 0].set_title('Distribution des interactions par utilisateur')
axes[0, 0].grid(alpha=0.3)

interactions_per_item = interactions_df.groupby('event_id').size()
interactions_per_item.hist(bins=30, ax=axes[0, 1], color='coral', edgecolor='black')
axes[0, 1].set_title('Distribution des interactions par événement')
axes[0, 1].grid(alpha=0.3)

evenements_df['categorie'].value_counts().plot(kind='barh', ax=axes[1, 0], color='lightgreen', edgecolor='black')
axes[1, 0].set_title('Répartition par catégorie')
axes[1, 0].grid(alpha=0.3, axis='x')

utilisateurs_df['profil'].value_counts().plot(kind='bar', ax=axes[1, 1], color='skyblue', edgecolor='black')
axes[1, 1].set_title('Répartition des profils utilisateurs')
axes[1, 1].grid(alpha=0.3, axis='y')

plt.tight_layout()
plt.savefig(base_dir / 'exploration_donnees.png', dpi=100, bbox_inches='tight')
print("\n✅ Graphiques d'exploration sauvegardés")

# ==================== PRÉPARATION ====================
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

print(f"✅ Utilisateurs : {num_users}")
print(f"✅ Événements : {num_items}")
print(f"✅ Catégories : {num_cats}\n")

# Encoder les interactions
interactions_df['user_idx'] = interactions_df['user_id'].map(user2idx)
interactions_df['item_idx'] = interactions_df['event_id'].map(item2idx)

# Split train/val/test
print("🔄 Split train / validation / test...\n")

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

# ==================== MODÈLE ====================
class RecoMF(nn.Module):
    """Modèle de factorisation matricielle"""
    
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

print("✅ Modèle RecoMF défini\n")

# ==================== DATASET ====================
class RecoDataset(Dataset):
    """Dataset pour les recommandations"""
    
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

# Créer datasets
train_dataset = RecoDataset(train_df, item2cat, num_items, 4)
val_dataset = RecoDataset(val_df, item2cat, num_items, 1)
test_dataset = RecoDataset(test_df, item2cat, num_items, 1)

train_loader = DataLoader(train_dataset, batch_size=512, shuffle=True)
val_loader = DataLoader(val_dataset, batch_size=512, shuffle=False)
test_loader = DataLoader(test_dataset, batch_size=512, shuffle=False)

print(f"✅ Datasets créés")
print(f"  - Train : {len(train_dataset)} samples")
print(f"  - Validation : {len(val_dataset)} samples")
print(f"  - Test : {len(test_dataset)} samples\n")

# ==================== MÉTRIQUES ====================
def recall_at_k(predictions, k=5):
    """Recall@k"""
    recalls = []
    for user_id, items in predictions.items():
        top_k_items = set([item_id for item_id, _ in items[:k]])
        relevant_items = set(interactions_df[interactions_df['user_id'] == user_id]['event_id'].tolist())
        
        if len(relevant_items) > 0:
            recall = len(top_k_items & relevant_items) / len(relevant_items)
            recalls.append(recall)
    
    return np.mean(recalls) if recalls else 0.0

def ndcg_at_k(predictions, k=5):
    """NDCG@k"""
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

print("✅ Métriques définies\n")

# ==================== ENTRAÎNEMENT ====================
print("=" * 70)
print("ENTRAÎNEMENT")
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
    # Train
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
    
    # Validation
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

# ==================== GRAPHIQUES ====================
fig, axes = plt.subplots(1, 2, figsize=(14, 5))

axes[0].plot(range(1, len(train_losses) + 1), train_losses, marker='o', linewidth=2)
axes[0].set_xlabel('Époque')
axes[0].set_ylabel('Loss')
axes[0].set_title('Courbe de Perte d\'Entraînement')
axes[0].grid(True, alpha=0.3)

axes[1].plot(range(1, len(val_ndcgs) + 1), val_ndcgs, marker='s', linewidth=2, color='green')
axes[1].axvline(x=best_epoch + 1, color='red', linestyle='--', label=f'Best (epoch {best_epoch + 1})')
axes[1].set_xlabel('Époque')
axes[1].set_ylabel('NDCG@5')
axes[1].set_title('NDCG@5 sur Validation')
axes[1].grid(True, alpha=0.3)
axes[1].legend()

plt.tight_layout()
plt.savefig(base_dir / 'courbes_entrainement.png', dpi=100, bbox_inches='tight')
print("✅ Graphiques d'entraînement sauvegardés\n")

# ==================== ÉVALUATION ====================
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

print(f"RecoMF (Test) :")
print(f"  - Recall@5 : {reco_recall:.4f}")
print(f"  - NDCG@5 : {reco_ndcg:.4f}\n")

# ==================== BASELINES ====================
print("BASELINES\n")

# Aléatoire
predictions_random = {}
for user_id in test_df['user_id'].unique():
    items = [(i, np.random.random()) for i in range(1, num_items + 1)]
    items.sort(key=lambda x: x[1], reverse=True)
    predictions_random[user_id] = items

random_recall = recall_at_k(predictions_random, k=5)
random_ndcg = ndcg_at_k(predictions_random, k=5)
print(f"Aléatoire : Recall@5={random_recall:.4f}, NDCG@5={random_ndcg:.4f}")

# Populaires
item_popularity = interactions_df['event_id'].value_counts()
predictions_popular = {}
for user_id in test_df['user_id'].unique():
    items = [(i, item_popularity.get(i, 0)) for i in range(1, num_items + 1)]
    items.sort(key=lambda x: x[1], reverse=True)
    predictions_popular[user_id] = items

popular_recall = recall_at_k(predictions_popular, k=5)
popular_ndcg = ndcg_at_k(predictions_popular, k=5)
print(f"Populaires : Recall@5={popular_recall:.4f}, NDCG@5={popular_ndcg:.4f}")

# Même catégorie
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
print(f"Même Catégorie : Recall@5={category_recall:.4f}, NDCG@5={category_ndcg:.4f}\n")

# Tableau comparatif
results = pd.DataFrame({
    'Méthode': ['RecoMF', 'Aléatoire', 'Populaires', 'Même Catégorie'],
    'Recall@5': [reco_recall, random_recall, popular_recall, category_recall],
    'NDCG@5': [reco_ndcg, random_ndcg, popular_ndcg, category_ndcg]
})

print("Tableau des résultats :")
print(results.to_string(index=False))

# Graphique
fig, axes = plt.subplots(1, 2, figsize=(14, 5))

axes[0].bar(results['Méthode'], results['Recall@5'], color=['blue', 'gray', 'orange', 'green'], alpha=0.7, edgecolor='black')
axes[0].set_ylabel('Recall@5')
axes[0].set_title('Comparaison Recall@5')
axes[0].grid(alpha=0.3, axis='y')

axes[1].bar(results['Méthode'], results['NDCG@5'], color=['blue', 'gray', 'orange', 'green'], alpha=0.7, edgecolor='black')
axes[1].set_ylabel('NDCG@5')
axes[1].set_title('Comparaison NDCG@5')
axes[1].grid(alpha=0.3, axis='y')

plt.tight_layout()
plt.savefig(base_dir / 'comparaison_baselines.png', dpi=100, bbox_inches='tight')
print("\n✅ Graphique de comparaison sauvegardé")

# ==================== SAUVEGARDE ====================
print("\n💾 Sauvegarde du modèle...\n")

checkpoint = {
    'state_dict': model.state_dict(),
    'hyperparams': {
        'num_users': num_users,
        'num_items': num_items,
        'num_cats': num_cats,
    },
    'mappings': {
        'user2idx': user2idx,
        'item2idx': item2idx,
        'cat2idx': cat2idx,
        'item2cat': item2cat,
    },
    'evaluation_metrics': {
        'test_recall@5': float(reco_recall),
        'test_ndcg@5': float(reco_ndcg),
    }
}

model_path = base_dir / 'reco_model.pt'
torch.save(checkpoint, model_path)
print(f"✅ Modèle sauvegardé : {model_path}")

# Vérifier le rechargement
checkpoint_loaded = torch.load(model_path, map_location=device)
print("✅ Modèle rechargé avec succès")

print("\n" + "=" * 70)
print("✅ ENTRAÎNEMENT ET ÉVALUATION COMPLÉTÉS")
print("=" * 70)
