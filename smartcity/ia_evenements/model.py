"""
Modèle de recommandation d'événements RecoMF.
Reprise exacte de la définition du notebook e3_entrainement.ipynb.
"""

import torch
import torch.nn as nn


class RecoMF(nn.Module):
    """
    Factorisation matricielle avec embeddings utilisateur/item/catégorie et MLP.
    Architecture:
    - Embeddings (user, item, category)
    - Fusion: concatenation des embeddings
    - MLP: 96 -> 64 -> 32 -> 1 (BCEWithLogitsLoss)
    """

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
            nn.Linear(32, 1),
        )

        nn.init.normal_(self.user_emb.weight, std=0.01)
        nn.init.normal_(self.item_emb.weight, std=0.01)
        nn.init.normal_(self.cat_emb.weight, std=0.01)

    def forward(self, user_idx, item_idx, cat_idx):
        x = torch.cat(
            [self.user_emb(user_idx), self.dropout(self.item_emb(item_idx)), self.cat_emb(cat_idx)],
            dim=1,
        )
        logits = self.mlp(x) + self.user_bias(user_idx) + self.item_bias(item_idx)
        return logits.squeeze(1)
