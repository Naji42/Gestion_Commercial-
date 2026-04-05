# GESTION/commercial/forms.py

from django import forms
from django.forms import inlineformset_factory
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.db.models import Sum, F, DecimalField, ExpressionWrapper, Value, Q
from django.db.models.functions import Coalesce

from .models import Client, Produit, Commande, LigneCommande

from django import forms
from django.forms import inlineformset_factory
from .models import CompteTreso, Facture, LigneFacture, Paiement, Client

from decimal import Decimal
from django import forms
from django.db.models import Sum, F, DecimalField, ExpressionWrapper, Value
from django.db.models.functions import Coalesce

from .models import Paiement, Facture


# ====================================================================
# I. Formulaires CRUD de base (Clients & Produits)
# ====================================================================

class ClientForm(forms.ModelForm):
    """Formulaire pour le modèle Client."""
    class Meta:
        model = Client
        fields = ['raison_sociale', 'ville', 'email', 'adresse']
        labels = {
            'raison_sociale': 'Raison Sociale/Nom de l\'entreprise',
            'ville': 'Ville',
            'email': 'Adresse Email',
            'adresse': 'Adresse Complète',
        }
        widgets = {
            'raison_sociale': forms.TextInput(attrs={'required': True}),
            'ville': forms.TextInput(attrs={'required': True}),
            'email': forms.EmailInput(attrs={'required': True}),
            'adresse': forms.TextInput(attrs={'required': True}),
        }


class ProduitForm(forms.ModelForm):
    """Formulaire pour le modèle Produit."""
    class Meta:
        model = Produit
        fields = ['nom', 'categorie', 'prix_unitaire', 'stock_disponible']
        labels = {
            'nom': 'Nom du Produit',
            'categorie': 'Catégorie',
            'prix_unitaire': 'Prix Unitaire (DH)',
            'stock_disponible': 'Stock Initial',
        }
        widgets = {
            'nom': forms.TextInput(attrs={'required': True}),
            'categorie': forms.TextInput(attrs={'required': True}),
            'prix_unitaire': forms.NumberInput(attrs={'required': True, 'step': '0.01'}),
            'stock_disponible': forms.NumberInput(attrs={'required': True, 'min': 0}),
        }

# ====================================================================

class CompteTresoForm(forms.ModelForm):
    class Meta:
        model = CompteTreso
        fields = ["nom", "solde_initial", "actif"]


class FactureForm(forms.ModelForm):
    class Meta:
        model = Facture
        # ✅ إزالة تاريخ الاستحقاق (Échéance)
        fields = ["client", "date_emission", "statut"]
        widgets = {
            "date_emission": forms.DateInput(format='%Y-%m-%d', attrs={"type": "date"}),
        }


class LigneFactureForm(forms.ModelForm):


    class Meta:
        model = LigneFacture
        fields = ["designation", "quantite", "prix_unitaire", "tva_taux"]


LigneFactureFormSet = inlineformset_factory(
    Facture, LigneFacture,
    form=LigneFactureForm,
    extra=1,
    can_delete=True,
    min_num=1,
    validate_min=True,
)


class PaiementForm(forms.ModelForm):
    class Meta:
        model = Paiement
        fields = ["facture", "mode", "date_paiement", "montant"]
        widgets = {
            "date_paiement": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # ✅ Limiter les choix du mode de paiement (Espèce / Banque)
        self.fields["mode"].choices = [
            ("espece", "Espèce"),
            ("banque", "Banque")]

        # ✅ Date de paiement = aujourd’hui (affichée mais non modifiable)
        today = timezone.localdate()
        self.initial["date_paiement"] = today
        self.fields["date_paiement"].disabled = True
        self.fields["date_paiement"].input_formats = ["%Y-%m-%d"]

        # ✅ Montant : jamais modifiable (création + modification)
        self.fields["montant"].disabled = True

        # ✅ Queryset des factures: uniquement celles qui ont un restant > 0
        # Calcul : paye = somme des paiements, restant = total_ttc - paye
        dec_field = DecimalField(max_digits=14, decimal_places=2)

        paye_expr = Coalesce(
            Sum("paiements__montant", output_field=dec_field),
            Value(Decimal("0.00"), output_field=dec_field),
            output_field=dec_field,
        )

        restant_expr = ExpressionWrapper(
            F("total_ttc") - paye_expr,
            output_field=dec_field,
        )

        qs = Facture.objects.annotate(paye=paye_expr, restant=restant_expr)

        # ✅ En modification: garder la facture actuelle visible même si restant = 0
        # ✅ En création: ne montrer que restant > 0
        if self.instance and getattr(self.instance, "facture_id", None):
            qs = qs.filter(Q(restant__gt=Decimal("0.00")) | Q(pk=self.instance.facture_id))
        else:
            qs = qs.filter(restant__gt=Decimal("0.00"))

        self.fields["facture"].queryset = qs.order_by("-date_emission", "-id")

        # ==========================================================
        # ✅ RÈGLE DEMANDÉE:
        # - Création: facture + mode modifiables
        # - Modification: mode seulement modifiable
        # ==========================================================
        if self.instance and self.instance.pk:
            # 🔒 En modification : on bloque facture, date_paiement et montant
            self.fields["facture"].disabled = True
            self.fields["date_paiement"].disabled = True
            self.fields["montant"].disabled = True

            # Affichage des valeurs actuelles
            self.initial["montant"] = self.instance.montant
            self.initial["date_paiement"] = self.instance.date_paiement
        else:
            # ✅ En création : facture + mode modifiables, date + montant bloqués
            # On tente de calculer le montant restant si une facture est sélectionnée
            facture_id = self.data.get("facture") or self.initial.get("facture")
            if facture_id:
                try:
                    facture_obj = Facture.objects.get(pk=facture_id)
                    self.initial["montant"] = self._compute_restant(facture_obj)
                except Facture.DoesNotExist:
                    self.initial["montant"] = Decimal("0.00")

    def _compute_restant(self, facture):
        """Calcule le restant à payer pour une facture."""
        dec_field = DecimalField(max_digits=14, decimal_places=2)
        paid = facture.paiements.aggregate(
            total=Coalesce(
                Sum("montant", output_field=dec_field),
                Value(Decimal("0.00"), output_field=dec_field),
                output_field=dec_field,
            )
        )["total"]
        restant = (facture.total_ttc or Decimal("0.00")) - (paid or Decimal("0.00"))
        if restant < 0:
            restant = Decimal("0.00")
        return restant

    def clean_date_paiement(self):
        # ✅ Sécurité serveur: en modification => on garde la valeur originale
        if self.instance and self.instance.pk:
            return self.instance.date_paiement
        # ✅ En création: aujourd’hui
        return timezone.localdate()

    def clean_facture(self):
        # ✅ Sécurité serveur: en modification => la facture ne doit jamais changer
        if self.instance and self.instance.pk:
            return self.instance.facture
        return self.cleaned_data.get("facture")

    def clean_montant(self):
        # ✅ Sécurité serveur: en modification => le montant ne doit jamais changer
        if self.instance and self.instance.pk:
            return self.instance.montant

        # ✅ En création: montant = restant calculé automatiquement
        facture = self.cleaned_data.get("facture")
        if not facture:
            return Decimal("0.00")
        return self._compute_restant(facture)



# II. Formulaires pour les Commandes (Commande et Lignes)
# ====================================================================

class CommandeForm(forms.ModelForm):
    """Formulaire pour le modèle Commande."""
    class Meta:
        model = Commande
        fields = ['client', 'date_commande', 'statut']
        widgets = {
            'date_commande': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'required': True}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        self.fields['date_commande'].input_formats = ['%Y-%m-%d']
        self.fields['date_commande'].widget.attrs['min'] = timezone.localdate().isoformat()

        # Création : par défaut brouillon
        if not self.instance.pk:
            self.fields['statut'].choices = [('brouillon', 'brouillon')]
            if not self.initial.get('date_commande'):
                self.initial['date_commande'] = timezone.localdate()

        # ==========================================================
        # MODIFICATION (commercial) :
        # - Afficher : brouillon, confirmée, préparée, préparée, annulée
        # - MAIS "annulée" n'est JAMAIS "(à valider)"
        # - "validée" ne s'affiche pas au commercial
        # ==========================================================
        if self.instance.pk and self.user is not None:
            role = getattr(self.user, 'role', '')
            if role == 'commercial' and not getattr(self.user, 'is_superuser', False):
                current = getattr(self.instance, 'statut', 'brouillon')
                demande = getattr(self.instance, 'statut_demande', None)

                # Valeur affichée : demande en cours sinon statut réel
                self.initial['statut'] = demande or current
                self.fields['statut'].label = 'Statut (demande au comptable)'

                allowed = ['brouillon', 'confirmée', 'préparée', 'annulée']
                choices = []
                for s in allowed:
                    if s == current:
                        choices.append((s, f"{s} (actuel)"))
                    elif s == 'annulée':
                        # ✅ annulée DIRECTE (pas "à valider")
                        choices.append((s, "annulée"))
                    else:
                        choices.append((s, f"{s} (à valider)"))

                self.fields['statut'].choices = choices

        # Champs obligatoires
        for field in self.fields.values():
            field.required = True

    def clean_date_commande(self):
        d = self.cleaned_data.get('date_commande')
        if d and d < timezone.localdate():
            raise ValidationError('تاريخ الطلب يجب أن يكون اليوم أو بعده.')
        return d

    def save(self, commit=True):
        """
        - Commercial :
          * si statut = annulée => annulation DIRECTE (pas statut_demande)
          * sinon => statut_demande (demande au comptable)
        - Comptable / superuser : enregistre le statut réel
        """
        instance = super().save(commit=False)

        user = getattr(self, 'user', None)
        role = getattr(user, 'role', '') if user else ''
        is_su = getattr(user, 'is_superuser', False) if user else False

        if instance.pk and role == 'commercial' and not is_su:
            requested = self.cleaned_data.get('statut')
            current = getattr(instance, 'statut', 'brouillon')

            # ✅ Annulation directe (pas à valider)
            if requested == 'annulée':
                instance.statut_demande = None
                if commit:
                    # annuler_commande() gère le stock + sauvegarde
                    instance.annuler_commande()
                else:
                    instance.statut = 'annulée'
                return instance

            # Sinon : demande au comptable
            if requested and requested != current:
                instance.statut_demande = requested
            else:
                instance.statut_demande = None

        else:
            # Comptable / superuser : statut réel + nettoyage demande
            if 'statut' in self.cleaned_data:
                instance.statut = self.cleaned_data.get('statut')
            instance.statut_demande = None

        if commit:
            instance.save()
        return instance


class LigneCommandeForm(forms.ModelForm):
    """Formulaire pour une seule LigneCommande (utilisé dans le Formset)."""

    class Meta:
        model = LigneCommande
        fields = ['produit', 'quantite', 'prix']
        widgets = {
            'quantite': forms.NumberInput(attrs={'required': True, 'min': 1}),
            'prix': forms.TextInput(attrs={'readonly': 'readonly', 'required': True}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['produit'].required = True
        self.fields['quantite'].required = True
        self.fields['prix'].required = True

    # =====================================================
    # ✅ VALIDATION BACKEND DU STOCK
    # =====================================================
    def clean_quantite(self):
        quantite = self.cleaned_data.get('quantite')
        produit = self.cleaned_data.get('produit')

        # Sécurité
        if not produit or quantite is None:
            return quantite

        stock_disponible = produit.stock_disponible

        # ❌ Quantité demandée > stock disponible
        if quantite > stock_disponible:
            raise ValidationError(
                f"Stock insuffisant : seulement {stock_disponible} unités disponibles."
            )

        return quantite

# III. Formset avec VALIDATION DU STOCK (important !)
# ====================================================================

class BaseLigneCommandeFormSet(forms.BaseInlineFormSet):
    """Formset pour valider que la quantité demandée est disponible en stock."""

    def clean(self):
        super().clean()

        for form in self.forms:
            if not form.cleaned_data:
                continue
            if form.cleaned_data.get("DELETE"):
                continue

            produit = form.cleaned_data.get("produit")
            quantite = form.cleaned_data.get("quantite")

            if produit and quantite:
                if quantite > produit.stock_disponible:
                    raise forms.ValidationError(
                        f"❌ Stock insuffisant pour le produit « {produit.nom} » : "
                        f"demande = {quantite}, stock = {produit.stock_disponible}"
                    )


# Création du formset
LigneCommandeFormSet = inlineformset_factory(
    Commande,
    LigneCommande,
    form=LigneCommandeForm,
    formset=BaseLigneCommandeFormSet,  # validation stock
    extra=1,           # <-- une ligne vide par défaut
    can_delete=True,
    min_num=1,
    validate_min=True,
)
