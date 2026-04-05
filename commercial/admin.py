# GESTION/commercial/admin.py

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth import get_user_model
from .models import Client, Produit, Commande, LigneCommande

# Récupérer votre modèle d'utilisateur personnalisé
CustomUser = get_user_model()


# ====================================================================
# I. Configuration de l'utilisateur personnalisé (CustomUser)
# ====================================================================

class CustomUserAdmin(BaseUserAdmin):
    """
    Configuration de l'interface d'administration pour CustomUser.
    Inclut le champ 'role' dans la liste et le formulaire d'édition.
    """
    # Champs affichés dans la liste des utilisateurs
    list_display = BaseUserAdmin.list_display + ('role',)
    
    # Champs de filtre
    list_filter = BaseUserAdmin.list_filter + ('role',)

    # Ordre et affichage des champs dans la page d'édition de l'utilisateur
    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('Informations personnelles', {'fields': ('first_name', 'last_name', 'email')}),
        # Groupe pour le rôle
        ('Permissions et Rôle', {'fields': ('is_active', 'is_staff', 'is_superuser', 'role', 'groups', 'user_permissions')}),
        ('Dates importantes', {'fields': ('last_login', 'date_joined')}),
    )

    # Ordre des champs lors de la création d'un nouvel utilisateur
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        (None, {'fields': ('role',)}),
    )


# Enregistrement du CustomUser avec sa configuration d'administration
admin.site.register(CustomUser, CustomUserAdmin)


# ====================================================================
# II. Configuration des Commandes (avec LigneCommande Inline)
# ====================================================================

class LigneCommandeInline(admin.TabularInline):
    """Permet d'éditer les lignes de commande directement sur la page de Commande."""
    model = LigneCommande
    extra = 1 # Montre un champ vide supplémentaire
    # Rendre 'prix' en lecture seule si vous voulez garantir qu'il n'est pas modifié après la création
    readonly_fields = ('prix',) 

class CommandeAdmin(admin.ModelAdmin):
    """Configuration pour le modèle Commande."""

    list_display = (
        'id',
        'client',
        'date_commande',
        'statut',
        'total_commande_ht',   # ✅ CORRIGÉ
        'utilisateur',
        'stock_applique',
    )

    list_filter = ('statut', 'date_commande', 'utilisateur')
    search_fields = ('client__raison_sociale', 'statut')

    inlines = [LigneCommandeInline]

    readonly_fields = (
        'total_commande_ht',   # ✅ CORRIGÉ
        'stock_applique',
    )

    # 🔒 Champs bloqués selon le statut
    def get_readonly_fields(self, request, obj=None):
        if obj and obj.statut != 'brouillon' and not request.user.is_superuser:
            return (
                'client',
                'date_commande',
                'utilisateur',
                'statut',
                'total_commande_ht',
                'stock_applique',
            )
        return self.readonly_fields

    # 👤 assigner l'utilisateur automatiquement
    def save_model(self, request, obj, form, change):
        if not obj.pk:
            obj.utilisateur = request.user
        super().save_model(request, obj, form, change)

    # ✅ Affichage admin du total
    def total_commande_ht(self, obj):
        return obj.total_commande_ht

    total_commande_ht.short_description = "Total commande (UM)"


# ====================================================================
# III. Enregistrement des autres modèles
# ====================================================================

class ClientAdmin(admin.ModelAdmin):
    list_display = ('raison_sociale', 'ville',  'email')
    search_fields = ('raison_sociale', 'email')

class ProduitAdmin(admin.ModelAdmin):
    list_display = ('nom', 'prix_unitaire', 'stock_disponible')
    search_fields = ('nom',)
    list_filter = ('stock_disponible',)


# Enregistrement des modèles
admin.site.register(Client, ClientAdmin)
admin.site.register(Produit, ProduitAdmin)
admin.site.register(Commande, CommandeAdmin)
# LigneCommande est géré via CommandeAdmin, pas besoin de l'enregistrer séparément