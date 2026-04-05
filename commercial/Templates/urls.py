from django.urls import path
from . import views

app_name = "commercial"

urlpatterns = [
    # =========================
    # 1) Accueil + Dashboard routing
    # =========================
    path("", views.index, name="index"),
    path("dashboard/", views.dashboard, name="dashboard"),

    # Dashboards par rôle
    path("dashboard/commercial/", views.dashboard_commercial, name="dashboard_commercial"),
    path("dashboard/stock/", views.dashboard_stock, name="dashboard_stock"),
    path("dashboard/comptable/", views.DashboardComptableView.as_view(), name="dashboard_comptable"),

    # =========================
    # 2) Analyses
    # =========================
    path("analyse/commercial/", views.analyse_commercial, name="analyse_commercial"),
    path("analyse/stock/", views.analyse_stock, name="analyse_stock"),

    # =========================
    # 3) Clients CRUD
    # =========================
    path("clients/", views.ClientListView.as_view(), name="client_list"),
    path("clients/nouveau/", views.ClientCreateView.as_view(), name="client_create"),
    path("clients/<int:pk>/", views.ClientDetailView.as_view(), name="client_detail"),
    path("clients/<int:pk>/modifier/", views.ClientUpdateView.as_view(), name="client_update"),
    path("clients/<int:pk>/supprimer/", views.ClientDeleteView.as_view(), name="client_delete"),

    # =========================
    # 4) Produits CRUD
    # =========================
    path("produits/", views.ProduitListView.as_view(), name="produit_list"),
    path("produits/nouveau/", views.ProduitCreateView.as_view(), name="produit_create"),
    path("produits/<int:pk>/", views.ProduitDetailView.as_view(), name="produit_detail"),
    path("produits/<int:pk>/modifier/", views.ProduitUpdateView.as_view(), name="produit_update"),
    path("produits/<int:pk>/supprimer/", views.ProduitDeleteView.as_view(), name="produit_delete"),

    # Ajouter stock (bouton +)
    path("produits/<int:pk>/ajouter-stock/", views.produit_ajouter_stock, name="produit_ajouter_stock"),

    # =========================
    # 5) Commandes CRUD
    # =========================
    path("commandes/", views.CommandeListView.as_view(), name="commande_list"),
    path("commandes/nouveau/", views.CommandeCreateView.as_view(), name="commande_create"),
    path("commandes/<int:pk>/", views.CommandeDetailView.as_view(), name="commande_detail"),
    path("commandes/<int:pk>/modifier/", views.CommandeUpdateView.as_view(), name="commande_update"),
    path("commandes/<int:pk>/supprimer/", views.CommandeDeleteView.as_view(), name="commande_delete"),
    path("commandes/<int:pk>/valider/", views.commande_valider, name="commande_valider"),
    


    # =========================
    # 6) API (AJAX)
    # =========================
    path("produit-data/<int:pk>/", views.get_produit_data, name="get_produit_data"),
    path("api/produits/", views.produits_list_data, name="produits_list_data"),
    path("api/produits/create/", views.produit_create_data, name="produit_create_data"),
    path("api/factures/<int:pk>/", views.get_facture_data, name="get_facture_data"),

    # =========================
    # 7) Statistiques + Charts (Page + APIs)
    # =========================
    path("statistiques/", views.statistiques_avances, name="statistiques_avances"),
    path("api/ca-mensuel-data/", views.ca_mensuel_data, name="ca_mensuel_data"),
    path("api/top-clients-data/", views.top_clients_data, name="top_clients_data"),
    path("api/top-produits-data/", views.top_produits_data, name="top_produits_data"),
    path("api/stats-kpi-data/", views.stats_kpi_data, name="stats_kpi_data"),

    # ✅ APIs إضافية (لازمين لصفحة statistiques_avances.html)
    path("api/commandes-statut-data/", views.commandes_statut_data, name="commandes_statut_data"),
    path("api/paiements-mensuels-data/", views.paiements_mensuels_data, name="paiements_mensuels_data"),

    # =========================
    # 8) Comptabilité (Comptes / Factures / Paiements)
    # =========================
    # Comptes
    path("comptes/", views.compte_list, name="compte_list"),
    path("comptes/new/", views.compte_create, name="compte_create"),
    path("comptes/<int:pk>/edit/", views.compte_update, name="compte_update"),
    path("comptes/<int:pk>/delete/", views.compte_delete, name="compte_delete"),

    # Factures
    path("factures/", views.facture_list, name="facture_list"),
    path("factures/new/", views.facture_create, name="facture_create"),
    path("factures/<int:pk>/", views.facture_detail, name="facture_detail"),
    path("factures/<int:pk>/edit/", views.facture_update, name="facture_update"),
    path("factures/<int:pk>/delete/", views.facture_delete, name="facture_delete"),

    # Paiements
    path("paiements/", views.paiement_list, name="paiement_list"),
    path("paiements/new/", views.paiement_create, name="paiement_create"),
    path("paiements/<int:pk>/edit/", views.paiement_update, name="paiement_update"),
    path("paiements/<int:pk>/delete/", views.paiement_delete, name="paiement_delete"),
]
