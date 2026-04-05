from django.db import models, transaction
from django.db.models import F
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.conf import settings
from decimal import Decimal
from django.db import transaction



# ------------------------------------------------------
#  UTILISATEUR PERSONNALISÉ
# ------------------------------------------------------
class CustomUser(AbstractUser):
    ROLES = [
        ("commercial", "Responsable Commercial"),
        ("stock", "Responsable Stock"),
        ("comptable", "Comptable")]
    role = models.CharField(max_length=20, choices=ROLES)

    groups = models.ManyToManyField(
        "auth.Group",
        related_name="custom_user_set",
        blank=True,
        help_text="The groups this user belongs to.",
        related_query_name="custom_user",
    )

    user_permissions = models.ManyToManyField(
        "auth.Permission",
        related_name="custom_user_permissions_set",
        blank=True,
        help_text="Specific permissions for this user.",
        related_query_name="custom_user",
    )


# ------------------------------------------------------
#  CLIENT
# ------------------------------------------------------
class Client(models.Model):
    raison_sociale = models.CharField(max_length=150)
    ville = models.CharField(max_length=100)
    email = models.EmailField(max_length=150)
    adresse = models.CharField(max_length=200, default="", blank=True)

    def __str__(self):
        return self.raison_sociale


# ------------------------------------------------------
#  PRODUIT
# ------------------------------------------------------
class Produit(models.Model):
    nom = models.CharField(max_length=100)
    categorie = models.CharField(max_length=50)
    prix_unitaire = models.DecimalField(max_digits=10, decimal_places=2)
    stock_disponible = models.IntegerField()

    def __str__(self):
        return self.nom


# ------------------------------------------------------
#  COMMANDE
# ------------------------------------------------------
class Commande(models.Model):
    STATUTS = [
        ("brouillon", "brouillon"),
        ("confirmée", "confirmée"),
        ("préparée", "préparée"),
        ("validée", "validée"),
        ("annulée", "annulée")]

    date_commande = models.DateField(default=timezone.now)
    statut = models.CharField(max_length=20, choices=STATUTS, default="brouillon")
    # ✅ Statut demandé par le commercial (en attente de validation comptable)
    #    Ex: confirmée / préparée / préparée. Le champ `statut` reste le statut validé.
    statut_demande = models.CharField(max_length=20, choices=STATUTS, null=True, blank=True)
    client = models.ForeignKey(Client, on_delete=models.CASCADE)
    utilisateur = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, blank=True)

    # 🔒 يمنع خصم المخزون مرتين
    stock_applique = models.BooleanField(default=False)

    def __str__(self):
        return f"Commande {self.id}"

    # ✅ مجموع الطلبية (HT) من خطوط الطلب
    @property
    def total_commande_ht(self):
        return sum(ligne.total_ligne for ligne in self.lignecommande_set.all())

    # ✅ خصم المخزون مرة واحدة
    def appliquer_stock(self):
        if self.stock_applique:
            return False, "Le stock a déjà été déduit."

        # نخصم المخزون ابتداءً من confirmée (وما بعد)
        if self.statut not in ["confirmée", "préparée", "préparée", "validée"]:
            return False, "Le stock n'est déduit qu'à la confirmation / préparation / livraison."

        with transaction.atomic():
            for ligne in self.lignecommande_set.select_related("produit").all():
                produit = ligne.produit

                if ligne.quantite > produit.stock_disponible:
                    raise ValidationError(
                        f"Stock insuffisant pour {produit.nom} (disponible : {produit.stock_disponible})"
                    )

                Produit.objects.filter(pk=produit.pk).update(
                    stock_disponible=F("stock_disponible") - ligne.quantite
                )

            self.stock_applique = True
            self.save(update_fields=["stock_applique"])

        return True, "Stock déduit avec succès."

    # ✅ إلغاء الطلب + إرجاع المخزون
    def annuler_commande(self):
        if not self.stock_applique:
            self.statut = "annulée"
            self.save(update_fields=["statut"])
            return True, "Commande annulée (aucun stock à restaurer)."

        with transaction.atomic():
            for ligne in self.lignecommande_set.select_related("produit").all():
                Produit.objects.filter(pk=ligne.produit.pk).update(
                    stock_disponible=F("stock_disponible") + ligne.quantite
                )

            self.stock_applique = False
            self.statut = "annulée"
            self.save(update_fields=["stock_applique", "statut"])

        return True, "Commande annulée et stock restauré."


# ------------------------------------------------------ les models comptable 

class CompteTreso(models.Model):
    nom = models.CharField(max_length=80, unique=True)  # Caisse / Banque ...
    solde_initial = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    actif = models.BooleanField(default=True)

    def __str__(self):
        return self.nom

    @property
    def solde_actuel(self):
        total_in = self.paiements.filter(sens="encaissement").aggregate(
            s=models.Sum("montant")
        )["s"] or Decimal("0")

        total_out = self.paiements.filter(sens="decaissement").aggregate(
            s=models.Sum("montant")
        )["s"] or Decimal("0")

        return (self.solde_initial or Decimal("0")) + total_in - total_out


class Facture(models.Model):
    STATUTS = [
        ("brouillon", "Brouillon"),
        ("emise", "Émise"),
        ("partielle", "Partiellement payée"),
        ("payee", "Payée"),
        ("annulee", "Annulée")]
    numero = models.CharField(max_length=30, unique=True, blank=True)
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="factures")
    # 🔗 Lien optionnel vers la commande d'origine (1 facture max par commande)
    # null/blank = compatibilité avec les factures créées manuellement.
    commande = models.OneToOneField(
        "Commande",
        on_delete=models.PROTECT,
        related_name="facture",
        null=True,
        blank=True,
    )

    date_emission = models.DateField(default=timezone.localdate)
    date_echeance = models.DateField(null=True, blank=True)

    total_ht = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_tva = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_ttc = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    statut = models.CharField(max_length=15, choices=STATUTS, default="brouillon")

    cree_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="factures_creees"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.numero or f"Facture #{self.pk}"

    @staticmethod
    def _gen_num(prefix: str) -> str:
        today = timezone.localdate()
        base = f"{prefix}-{today:%Y}-"
        last = Facture.objects.filter(numero__startswith=base).order_by("-numero").first()
        if last and last.numero:
            try:
                seq = int(last.numero.split("-")[-1])
            except Exception:
                seq = 0
        else:
            seq = 0
        return f"{base}{seq+1:05d}"

    def save(self, *args, **kwargs):
        if not self.numero:
            self.numero = self._gen_num("FV")
        super().save(*args, **kwargs)

    def recalculer_totaux(self):
        lignes = self.lignes.all()
        total_ht = Decimal("0")
        total_tva = Decimal("0")

        for l in lignes:
            ht = (Decimal(str(l.quantite)) * Decimal(str(l.prix_unitaire)))
            tva = ht * (Decimal(str(l.tva_taux)) / Decimal("100"))
            total_ht += ht
            total_tva += tva

        self.total_ht = total_ht
        self.total_tva = total_tva
        self.total_ttc = total_ht + total_tva
        self.save(update_fields=["total_ht", "total_tva", "total_ttc"])

    def montant_paye(self):
        return self.paiements.aggregate(s=models.Sum("montant"))["s"] or Decimal("0")

    def maj_statut_paiement(self):
        if self.statut == "annulee":
            return

        paye = self.montant_paye()
        total = self.total_ttc or Decimal("0")

        if paye <= 0:
            self.statut = "emise" if self.statut != "brouillon" else "brouillon"
        elif paye < total:
            self.statut = "partielle"
        else:
            self.statut = "payee"

        self.save(update_fields=["statut"])


class LigneFacture(models.Model):
    facture = models.ForeignKey(Facture, on_delete=models.CASCADE, related_name="lignes")
    designation = models.CharField(max_length=160)
    quantite = models.DecimalField(max_digits=12, decimal_places=2, default=1)
    prix_unitaire = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tva_taux = models.DecimalField(max_digits=5, decimal_places=2, default=0)  # 0..100

    def __str__(self):
        return f"{self.designation}"


class Paiement(models.Model):
    SENS = [
        ("encaissement", "Encaissement"),
        ("decaissement", "Décaissement")]
    # ✅ فقط كاش / تحويل
    MODES = [
        ("espece", "Cash"),
        ("banque", "Tranfer")]

    sens = models.CharField(max_length=15, choices=SENS, default="encaissement")

    facture = models.ForeignKey(
        Facture,
        on_delete=models.PROTECT,
        related_name="paiements",
        null=True, blank=True
    )

    compte = models.ForeignKey(CompteTreso, on_delete=models.PROTECT, related_name="paiements")
    mode = models.CharField(max_length=20, choices=MODES, default="espece")

    # ✅ تاريخ الدفع: اليوم فقط
    date_paiement = models.DateField(default=timezone.localdate)
    montant = models.DecimalField(max_digits=14, decimal_places=2)

    categorie = models.CharField(max_length=80, blank=True)     # utile pour dépenses
    description = models.CharField(max_length=200, blank=True)
    reference = models.CharField(max_length=100, blank=True)

    cree_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="paiements_crees"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.get_sens_display()} - {self.montant}"

    @staticmethod
    def _get_or_create_compte(nom: str):
        obj = CompteTreso.objects.filter(nom__iexact=nom).first()
        if obj:
            return obj
        return CompteTreso.objects.create(nom=nom, solde_initial=0, actif=True)

    def clean(self):
        if self.montant is None or self.montant <= 0:
            raise ValidationError("Le montant doit être > 0.")

        # ✅ الفلوس ما كتخرجش: sens دائماً encaissement
        if self.sens != "encaissement":
            self.sens = "encaissement"

        # ✅ تاريخ الدفع = اليوم فقط
        if self.date_paiement and self.date_paiement != timezone.localdate():
            raise ValidationError({"date_paiement": "تاريخ الدفع يجب أن يكون تاريخ اليوم فقط."})

    def save(self, *args, **kwargs):
        # ✅ فرض القيم تلقائياً
        self.sens = "encaissement"
        self.date_paiement = timezone.localdate()

        # ✅ compte تلقائيا حسب mode
        if self.mode == "espece":
            self.compte = self._get_or_create_compte("Caisse")
        else:
            self.compte = self._get_or_create_compte("Banque")

        super().save(*args, **kwargs)
        if self.facture:
            self.facture.maj_statut_paiement()



#  LIGNE COMMANDE
# ------------------------------------------------------
class LigneCommande(models.Model):
    commande = models.ForeignKey(Commande, on_delete=models.CASCADE)
    produit = models.ForeignKey(Produit, on_delete=models.CASCADE)
    quantite = models.PositiveIntegerField()
    prix = models.DecimalField(max_digits=10, decimal_places=2)

    @property
    def total_ligne(self):
        return self.quantite * self.prix
