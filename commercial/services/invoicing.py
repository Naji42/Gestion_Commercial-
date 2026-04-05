from __future__ import annotations

from decimal import Decimal
from django.db import transaction

from commercial.models import Facture, LigneFacture


@transaction.atomic
def create_facture_from_commande(commande, user=None, statut: str = "emise"):
    """Create (or return existing) sales invoice from a Commande.

    Sales-only version:
    - Facture is linked directly to Client (no Client).
    - Copies LigneCommande into LigneFacture.
    - Recalculates totals and payment status.

    Idempotent: one invoice per commande.
    """
    # If already linked, return it (Commande <-> Facture is OneToOne via Facture.commande)
    existing = Facture.objects.filter(commande=commande).first()
    if existing:
        return existing

    facture = Facture.objects.create(
        client=commande.client,
        statut=statut,
        cree_par=user,
        commande=commande,
    )

    for lc in commande.lignecommande_set.select_related("produit").all():
        LigneFacture.objects.create(
            facture=facture,
            designation=lc.produit.nom,
            quantite=Decimal(lc.quantite),
            prix_unitaire=lc.prix,
            tva_taux=Decimal("0"),
        )

    facture.recalculer_totaux()
    facture.maj_statut_paiement()
    return facture
