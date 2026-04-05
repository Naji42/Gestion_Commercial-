# views.py
# ============================================================
# Vues principales (Dashboards / CRUD / Analyses / API stats)
# ============================================================

from datetime import datetime, date, timedelta, time

from django.db import transaction
from django.db.models import (
    Q, Sum, F, DecimalField, ExpressionWrapper, Case, When,
    Value, IntegerField
)
import json
from django.db.models.functions import TruncMonth, Coalesce
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse_lazy
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView, View
from django.views.decorators.http import require_POST
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.decorators import user_passes_test, login_required
from django.contrib import messages
from django.http import JsonResponse
from django.utils.timezone import now
from django.utils import timezone
from django.core.paginator import Paginator
from django.db.models.fields import DateField, DateTimeField
from django.db import connection

from .mixins import RoleRequiredMixin
from .models import Client, Produit, Commande, LigneCommande
from .forms import ClientForm, ProduitForm, CommandeForm, LigneCommandeFormSet

from .models import CompteTreso, Facture, Paiement
from .forms import CompteTresoForm, FactureForm, LigneFactureFormSet, PaiementForm

# Service facture
from .services.invoicing import create_facture_from_commande


# ============================================================
# 1) Décorateur : accès selon rôle
# ============================================================
def role_required(roles):
    """
    Autorise uniquement les utilisateurs connectés dont user.role est dans 'roles'.
    Les superusers passent toujours.
    """
    def check_role(user):
        if user.is_superuser:
            return True
        return user.is_authenticated and getattr(user, "role", None) in roles
    return user_passes_test(check_role, login_url="/accounts/login/")


# ============================================================
# 2) STOCK : Ajouter quantité (sans écraser l'existant)
# ============================================================
@require_POST
@role_required(["stock"])
def produit_ajouter_stock(request, pk):
    try:

        qte = int(request.POST.get("qte", "0"))
        with connection.cursor() as cur:
            cur.execute("SELECT commercial_ajouter_stock(%s, %s);", [pk, qte])
        messages.success(request, f"✅ Stock ajouté : +{qte}.")
    except Exception as e:
        messages.error(request, f"❌ Erreur : {e}")
    return redirect("commercial:produit_list")


# ============================================================

@login_required
@require_POST
def commande_annuler(request, pk):
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT commercial_annuler_commande(%s);", [pk])
        messages.success(request, "✅ Commande annulée (stock restauré si nécessaire).")
    except Exception as e:
        messages.error(request, f"❌ Erreur : {e}")
    return redirect("commercial:commande_detail", pk=pk)





# 3) API – Produits (AJAX)
# ============================================================
@role_required(["stock"])
def produit_create_data(request):
    if request.method != "POST":
        return JsonResponse({"error": "Méthode non autorisée"}, status=405)

    form = ProduitForm(request.POST)
    if form.is_valid():
        produit = form.save()
        return JsonResponse({
            "id": produit.id,
            "nom": produit.nom,
            "categorie": produit.categorie,
            "prix_unitaire": float(produit.prix_unitaire),
            "stock": int(produit.stock_disponible),
        })

    return JsonResponse({"errors": form.errors}, status=400)


@role_required(["commercial", "stock", "comptable"])
def produits_list_data(request):
    produits = (
        Produit.objects
        .values("id", "nom", "prix_unitaire", "stock_disponible")
        .order_by("nom")
    )
    out = []
    for p in produits:
        out.append({
            "id": p["id"],
            "nom": p["nom"],
            "prix_unitaire": float(p["prix_unitaire"]),
            "stock": int(p["stock_disponible"]),
        })
    return JsonResponse({"produits": out})


@role_required(["commercial", "stock", "comptable"])
def get_produit_data(request, pk):
    produit = get_object_or_404(Produit, pk=pk)
    return JsonResponse({
        "prix_unitaire": float(produit.prix_unitaire),
        "stock": int(produit.stock_disponible),
        "categorie": produit.categorie,
    })


@role_required(["comptable"])
def get_facture_data(request, pk):
    facture = get_object_or_404(Facture, pk=pk)
    total = float(facture.total_ttc or 0)
    paye = float(facture.montant_paye() or 0)
    restant = max(total - paye, 0)

    return JsonResponse({
        "numero": facture.numero,
        "sens": "encaissement",
        "total_ttc": total,
        "montant_paye": paye,
        "restant": restant,
        "date": timezone.localdate().isoformat(),
    })


# ============================================================
# 4) Routage dashboard
# ============================================================
def index(request):
    if request.user.is_authenticated:
        return redirect("commercial:dashboard")
    return redirect("login")


@role_required(["commercial", "stock", "comptable"])
def dashboard(request):
    role = getattr(request.user, "role", None)
    if role == "commercial":
        return redirect("commercial:dashboard_commercial")
    if role == "stock":
        return redirect("commercial:dashboard_stock")
    if role == "comptable":
        return redirect("commercial:dashboard_comptable")
    return redirect("commercial:dashboard_commercial")


# ============================================================
# 5) Dashboards
# ============================================================
@role_required(["commercial"])
def dashboard_commercial(request):
    mois_actuel = timezone.localdate().month
    annee_actuelle = timezone.localdate().year

    ligne_total = ExpressionWrapper(
        F("quantite") * F("prix"),
        output_field=DecimalField(max_digits=12, decimal_places=2),
    )

    # CA du mois (commandes validées)
    ca_mois = (
        LigneCommande.objects.filter(
            commande__statut="validée",
            commande__date_commande__month=mois_actuel,
            commande__date_commande__year=annee_actuelle,
        )
        .aggregate(total=Coalesce(Sum(ligne_total), 0, output_field=DecimalField(max_digits=12, decimal_places=2)))
    )["total"]

    commandes_en_attente = Commande.objects.exclude(statut__in=["validée", "annulée"]).count()
    alertes_critiques = Produit.objects.filter(stock_disponible__lt=5).count()
    commandes_recentes = Commande.objects.select_related("client").order_by("-date_commande")[:10]

    return render(request, "commercial/dashboard_commercial.html", {
        "total_clients": Client.objects.count(),
        "ca_mois": ca_mois,
        "commandes_en_attente": commandes_en_attente,
        "alertes_critiques": alertes_critiques,
        "commandes_recentes": commandes_recentes,
    })


@role_required(["stock"])
def dashboard_stock(request):
    alertes_critiques = Produit.objects.filter(stock_disponible__lt=5).count()
    ruptures = Produit.objects.filter(stock_disponible=0).count()
    total_produits = Produit.objects.count()
    commandes_a_traiter = Commande.objects.filter(statut="confirmée").count()

    return render(request, "commercial/dashboard_stock.html", {
        "alertes_critiques": alertes_critiques,
        "ruptures": ruptures,
        "total_produits": total_produits,
        "commandes_a_traiter": commandes_a_traiter,
        "produits_critiques": Produit.objects.filter(stock_disponible__lt=5).order_by("stock_disponible")[:10],
    })


class DashboardComptableView(LoginRequiredMixin, RoleRequiredMixin, View):
    required_roles = ["comptable"]

    def get(self, request):
        # Le comptable valide uniquement les "confirmée"
        etapes_a_valider = ["confirmée"]

        commandes_a_valider_qs = (
            Commande.objects
            .filter(
                Q(statut_demande__in=etapes_a_valider) |
                (
                    Q(statut__in=etapes_a_valider) &
                    (Q(statut_demande__isnull=True) | Q(statut_demande=""))
                )
            )
            .exclude(statut="validée")
            .exclude(statut="annulée")
            .select_related("client")
            .order_by("-date_commande", "-id")
        )

        commandes_validees_qs = (
            Commande.objects
            .filter(statut="validée")
            .select_related("client")
            .order_by("-date_commande", "-id")
        )

        ligne_total = ExpressionWrapper(
            F("quantite") * F("prix"),
            output_field=DecimalField(max_digits=12, decimal_places=2),
        )

        ca_valide = (
            LigneCommande.objects
            .filter(commande__statut="validée")
            .aggregate(total=Coalesce(Sum(ligne_total), 0, output_field=DecimalField(max_digits=12, decimal_places=2)))
        )["total"]

        ca_en_attente = (
            LigneCommande.objects
            .filter(commande__in=commandes_a_valider_qs)
            .aggregate(total=Coalesce(Sum(ligne_total), 0, output_field=DecimalField(max_digits=12, decimal_places=2)))
        )["total"]

        paginator = Paginator(commandes_a_valider_qs, 5)
        page_number = request.GET.get("page")
        page_obj = paginator.get_page(page_number)

        context = {
            "nb_a_valider": commandes_a_valider_qs.count(),
            "nb_validees": commandes_validees_qs.count(),
            "ca_valide": ca_valide,
            "ca_en_attente": ca_en_attente,
            "commandes_a_valider": page_obj.object_list,
            "page_obj": page_obj,
            "is_paginated": page_obj.has_other_pages(),
            "dernieres_validees": commandes_validees_qs[:5],
        }

        return render(request, "commercial/dashboard_comptable.html", context)


# ============================================================
# 6) Clients CRUD
# ============================================================
class ClientListView(LoginRequiredMixin, RoleRequiredMixin, ListView):
    required_roles = ["commercial", "comptable"]
    model = Client
    template_name = "commercial/client_list.html"
    context_object_name = "clients"
    paginate_by = 5

    def get_queryset(self):
        q = self.request.GET.get("q", "").strip()
        qs = Client.objects.all().order_by("raison_sociale")
        if q:
            qs = qs.filter(
                Q(raison_sociale__icontains=q) |
                Q(ville__icontains=q) |
                Q(email__icontains=q)
            )
        return qs


class ClientDetailView(LoginRequiredMixin, RoleRequiredMixin, DetailView):
    required_roles = ["commercial", "comptable"]
    model = Client
    template_name = "commercial/client_detail.html"


class ClientCreateView(LoginRequiredMixin, RoleRequiredMixin, CreateView):
    required_roles = ["commercial"]
    model = Client
    form_class = ClientForm
    template_name = "commercial/client_form.html"
    success_url = reverse_lazy("commercial:client_list")


class ClientUpdateView(LoginRequiredMixin, RoleRequiredMixin, UpdateView):
    required_roles = ["commercial"]
    model = Client
    form_class = ClientForm
    template_name = "commercial/client_form.html"

    def get_success_url(self):
        return reverse_lazy("commercial:client_detail", kwargs={"pk": self.object.pk})


class ClientDeleteView(LoginRequiredMixin, RoleRequiredMixin, DeleteView):
    required_roles = ["commercial"]
    model = Client
    template_name = "commercial/client_confirm_delete.html"
    success_url = reverse_lazy("commercial:client_list")


# ============================================================
# 7) Produits CRUD
# ============================================================
class ProduitListView(LoginRequiredMixin, RoleRequiredMixin, ListView):
    required_roles = ["commercial", "stock"]
    model = Produit
    template_name = "commercial/produit_list.html"
    context_object_name = "produits"
    ordering = ["-id"]
    paginate_by = 5


class ProduitDetailView(LoginRequiredMixin, RoleRequiredMixin, DetailView):
    required_roles = ["commercial", "stock"]
    model = Produit
    template_name = "commercial/produit_detail.html"


class ProduitCreateView(LoginRequiredMixin, RoleRequiredMixin, CreateView):
    required_roles = ["stock"]
    model = Produit
    form_class = ProduitForm
    template_name = "commercial/produit_form.html"

    def get_success_url(self):
        next_url = self.request.POST.get("next") or self.request.GET.get("next")
        return next_url or reverse_lazy("commercial:produit_list")


class ProduitUpdateView(LoginRequiredMixin, RoleRequiredMixin, UpdateView):
    required_roles = ["stock"]
    model = Produit
    form_class = ProduitForm
    template_name = "commercial/produit_form.html"

    def get_success_url(self):
        next_url = self.request.POST.get("next") or self.request.GET.get("next")
        return next_url or reverse_lazy("commercial:produit_detail", kwargs={"pk": self.object.pk})


class ProduitDeleteView(LoginRequiredMixin, RoleRequiredMixin, DeleteView):
    required_roles = ["stock"]
    model = Produit
    template_name = "commercial/produit_confirm_delete.html"
    success_url = reverse_lazy("commercial:produit_list")


# ============================================================
# 8) Commandes CRUD
# ============================================================
class CommandeListView(LoginRequiredMixin, RoleRequiredMixin, ListView):
    required_roles = ["commercial", "stock", "comptable"]
    model = Commande
    template_name = "commercial/commande_list.html"
    context_object_name = "commandes"
    ordering = ["-date_commande", "-id"]
    paginate_by = 5

    def get_queryset(self):
        qs = Commande.objects.select_related("client")

        role = getattr(self.request.user, "role", "")
        # Le comptable ne voit pas "préparée" (sauf superuser)
        if role == "comptable" and not self.request.user.is_superuser:
            qs = qs.filter(statut__in=["confirmée", "validée"])

        statut = self.request.GET.get("statut", "").strip()
        if statut:
            qs = qs.filter(statut=statut)

        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(Q(client__raison_sociale__icontains=q) | Q(pk__icontains=q))

        # Mettre les "validée" en dernier
        qs = qs.annotate(
            ordre_validation=Case(
                When(statut="validée", then=Value(1)),
                default=Value(0),
                output_field=IntegerField(),
            )
        ).order_by("ordre_validation", "-date_commande", "-id")

        return qs


class CommandeDetailView(LoginRequiredMixin, RoleRequiredMixin, DetailView):
    required_roles = ["commercial", "stock", "comptable"]
    model = Commande
    template_name = "commercial/commande_detail.html"


class CommandeUpdateView(LoginRequiredMixin, RoleRequiredMixin, View):
    required_roles = ["commercial", "comptable"]
    template_name = "commercial/commande_form.html"

    def _get_formset_class(self):
        FormSetClass = LigneCommandeFormSet
        try:
            FormSetClass.extra = 0
        except Exception:
            pass
        return FormSetClass

    def get(self, request, pk, *args, **kwargs):
        commande = get_object_or_404(Commande, pk=pk)
        FormSetClass = self._get_formset_class()

        return render(request, self.template_name, {
            "form": CommandeForm(instance=commande, user=request.user),
            "formset": FormSetClass(instance=commande),
            "commande": commande,
        })

    def post(self, request, pk, *args, **kwargs):
        commande = get_object_or_404(Commande, pk=pk)
        FormSetClass = self._get_formset_class()

        form = CommandeForm(request.POST, instance=commande, user=request.user)
        formset = FormSetClass(request.POST, instance=commande)

        if not (form.is_valid() and formset.is_valid()):
            messages.error(request, "❌ Erreur dans le formulaire.")
            return render(request, self.template_name, {"form": form, "formset": formset, "commande": commande})

        # Préparer items pour PG
        items = []
        for f in formset:
            if not getattr(f, "cleaned_data", None):
                continue

            # supprimer une ligne => on ne l'envoie pas (PG fera le delete)
            if f.cleaned_data.get("DELETE"):
                continue

            produit = f.cleaned_data.get("produit")
            quantite = f.cleaned_data.get("quantite")
            prix = f.cleaned_data.get("prix")

            if produit and quantite is not None and prix is not None:
                line_obj = f.cleaned_data.get("id")  # LigneCommande instance ou None
                items.append({
                    "id": line_obj.id if line_obj else None,
                    "produit_id": produit.id,
                    "quantite": int(quantite),
                    "prix": str(prix),
                })

        try:
            with transaction.atomic():
                with connection.cursor() as cur:
                    cur.execute(
                        "SELECT commercial_update_commande(%s, %s, %s, %s::jsonb);",
                        [pk, form.cleaned_data["client"].id, form.cleaned_data["statut"], json.dumps(items)]
                    )
                    commande_id = cur.fetchone()[0]

            messages.success(request, "✅ Commande modifiée avec succès.")
            return redirect("commercial:commande_detail", pk=commande_id)

        except Exception as e:
            messages.error(request, f"❌ Erreur BD : {e}")
            return render(request, self.template_name, {"form": form, "formset": formset, "commande": commande})

class CommandeDeleteView(LoginRequiredMixin, RoleRequiredMixin, DeleteView):
    required_roles = ["commercial", "comptable"]
    model = Commande
    template_name = "commercial/commande_confirm_delete.html"
    success_url = reverse_lazy("commercial:commande_list")


# ============================================================
# 9) Validation commande (Comptable)
# ============================================================
@login_required
@require_POST
def commande_valider(request, pk):
    if getattr(request.user, "role", "") != "comptable" and not request.user.is_superuser:
        messages.error(request, "Accès refusé.")
        return redirect("commercial:dashboard")

    commande = get_object_or_404(Commande, pk=pk)

    try:
        with transaction.atomic():
            # 1) valider + facture via PostgreSQL
            with connection.cursor() as cur:
                cur.execute(
                    "SELECT commercial_comptable_valider_commande(%s, %s);",
                    [pk, request.user.id]
                )
                facture_id = cur.fetchone()[0]

            # 2) ✅ diminuer le stock UNE SEULE FOIS (Django)
            ok, msg = commande.appliquer_stock()
            if not ok:
                raise Exception(msg)

        messages.success(request, f"✅ Commande validée. Facture créée (ID={facture_id}). {msg}")
    except Exception as e:
        messages.error(request, f"❌ Erreur validation : {e}")

    return redirect("commercial:commande_detail", pk=pk)


# ============================================================
# 10) Compta CRUD (Compte / Facture / Paiement)
# ============================================================
def comptable_only(request):
    if request.user.is_superuser:
        return True
    return request.user.is_authenticated and getattr(request.user, "role", "") == "comptable"


def require_comptable(request):
    return comptable_only(request)


@login_required
def compte_list(request):
    if not require_comptable(request):
        return redirect("commercial:dashboard")
    qs = CompteTreso.objects.order_by("nom")
    return render(request, "commercial/compte_list.html", {"comptes": qs})


@login_required
def compte_create(request):
    if not require_comptable(request):
        return redirect("commercial:dashboard")
    if not request.user.is_superuser:
        messages.error(request, "Accès refusé : vous ne pouvez pas créer un compte de trésorerie.")
        return redirect("commercial:compte_list")

    if request.method == "POST":
        form = CompteTresoForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "✅ Compte créé.")
            return redirect("commercial:compte_list")
    else:
        form = CompteTresoForm()
    return render(request, "commercial/compte_form.html", {"form": form})


@login_required
def compte_update(request, pk):
    if not require_comptable(request):
        return redirect("commercial:dashboard")
    if not request.user.is_superuser:
        messages.error(request, "Accès refusé : vous ne pouvez pas modifier un compte de trésorerie.")
        return redirect("commercial:compte_list")

    obj = get_object_or_404(CompteTreso, pk=pk)
    if request.method == "POST":
        form = CompteTresoForm(request.POST, instance=obj)
        if form.is_valid():
            form.save()
            messages.success(request, "✅ Compte modifié.")
            return redirect("commercial:compte_list")
    else:
        form = CompteTresoForm(instance=obj)
    return render(request, "commercial/compte_form.html", {"form": form, "obj": obj})


@login_required
def compte_delete(request, pk):
    if not require_comptable(request):
        return redirect("commercial:dashboard")
    messages.error(request, "Suppression désactivée : vous ne pouvez pas supprimer un compte de trésorerie.")
    return redirect("commercial:compte_list")


@login_required
def facture_list(request):
    if not require_comptable(request):
        return redirect("commercial:dashboard")
    qs = Facture.objects.select_related("client", "commande").order_by("-date_emission", "-id")

    paginator = Paginator(qs, 5)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    return render(request, "commercial/facture_list.html", {
        "factures": page_obj.object_list,
        "page_obj": page_obj,
        "is_paginated": page_obj.has_other_pages(),
    })


@login_required
def facture_detail(request, pk):
    if not require_comptable(request):
        return redirect("commercial:dashboard")
    facture = get_object_or_404(Facture.objects.select_related("client", "commande"), pk=pk)
    return render(request, "commercial/facture_detail.html", {"facture": facture})


@login_required
def facture_create(request):
    if not require_comptable(request):
        return redirect("commercial:dashboard")
    if not request.user.is_superuser:
        messages.error(request, "Accès refusé : consultation uniquement.")
        return redirect("commercial:facture_list")

    if request.method == "POST":
        form = FactureForm(request.POST)
        formset = LigneFactureFormSet(request.POST)

        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                facture = form.save(commit=False)
                facture.cree_par = request.user
                facture.save()

                formset.instance = facture
                formset.save()

                facture.recalculer_totaux()
                facture.maj_statut_paiement()

            messages.success(request, "✅ Facture créée.")
            return redirect("commercial:facture_detail", pk=facture.pk)
    else:
        form = FactureForm()
        formset = LigneFactureFormSet()

    return render(request, "commercial/facture_form.html", {"form": form, "formset": formset})


@login_required
def facture_update(request, pk):
    if not require_comptable(request):
        return redirect("commercial:dashboard")
    if not request.user.is_superuser:
        messages.error(request, "Accès refusé : consultation uniquement.")
        return redirect("commercial:facture_list")

    facture = get_object_or_404(Facture, pk=pk)

    if request.method == "POST":
        form = FactureForm(request.POST, instance=facture)
        formset = LigneFactureFormSet(request.POST, instance=facture)

        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                form.save()
                formset.save()
                facture.recalculer_totaux()
                facture.maj_statut_paiement()

            messages.success(request, "✅ Facture modifiée.")
            return redirect("commercial:facture_detail", pk=facture.pk)
    else:
        form = FactureForm(instance=facture)
        formset = LigneFactureFormSet(instance=facture)

    return render(request, "commercial/facture_form.html", {"form": form, "formset": formset, "facture": facture})


@login_required
def facture_delete(request, pk):
    if not require_comptable(request):
        return redirect("commercial:dashboard")
    if not request.user.is_superuser:
        messages.error(request, "Accès refusé : consultation uniquement.")
        return redirect("commercial:facture_list")

    facture = get_object_or_404(Facture, pk=pk)
    if request.method == "POST":
        facture.delete()
        messages.success(request, "✅ Facture supprimée.")
        return redirect("commercial:facture_list")
    return render(request, "commercial/confirm_delete.html", {"obj": facture, "title": "Supprimer Facture"})


@login_required
def paiement_list(request):
    if not require_comptable(request):
        return redirect("commercial:dashboard")
    qs = Paiement.objects.select_related("facture", "compte").order_by("-date_paiement", "-id")

    paginator = Paginator(qs, 5)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    return render(request, "commercial/paiement_list.html", {
        "paiements": page_obj.object_list,
        "page_obj": page_obj,
        "is_paginated": page_obj.has_other_pages(),
    })


@login_required
def paiement_create(request):
    if not require_comptable(request):
        return redirect("commercial:dashboard")

    if request.method == "POST":
        form = PaiementForm(request.POST)
        if form.is_valid():
            p = form.save(commit=False)
            p.cree_par = request.user
            p.save()
            messages.success(request, "✅ Paiement enregistré.")
            return redirect("commercial:paiement_list")
    else:
        form = PaiementForm()

    return render(request, "commercial/paiement_form.html", {"form": form})


@login_required
def paiement_update(request, pk):
    if not require_comptable(request):
        return redirect("commercial:dashboard")

    obj = get_object_or_404(Paiement, pk=pk)

    if request.method == "POST":
        form = PaiementForm(request.POST, instance=obj)

        if form.is_valid():
            p = form.save(commit=False)

            # ✅ ممنوع تغيير facture في التعديل
            p.facture = obj.facture

            # ✅ ممنوع تغيير montant و date في التعديل (إذا تحب تثبيتهم)
            p.montant = obj.montant
            p.date_paiement = obj.date_paiement

            p.cree_par = request.user
            p.save()

            messages.success(request, "✅ Paiement modifié.")
            return redirect("commercial:paiement_list")
    else:
        form = PaiementForm(instance=obj)

    return render(request, "commercial/paiement_form.html", {"form": form, "obj": obj})


@login_required
def paiement_delete(request, pk):
    if not require_comptable(request):
        return redirect("commercial:dashboard")
    obj = get_object_or_404(Paiement, pk=pk)
    if request.method == "POST":
        obj.delete()
        messages.success(request, "✅ Paiement supprimé.")
        return redirect("commercial:paiement_list")
    return render(request, "commercial/confirm_delete.html", {"obj": obj, "title": "Supprimer Paiement"})


# ============================================================
# 11) Outils : dates & séries mensuelles
# ============================================================
def _parse_date(s: str):
    """Parse YYYY-MM-DD -> date ou None."""
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _add_month(d: date) -> date:
    """Retourne le 1er jour du mois suivant."""
    if d.month == 12:
        return date(d.year + 1, 1, 1)
    return date(d.year, d.month + 1, 1)


def _months_between(start_d: date, end_d: date):
    """Liste des débuts de mois entre start et end (inclus)."""
    cur = _month_start(start_d)
    last = _month_start(end_d)
    out = []
    while cur <= last:
        out.append(cur)
        cur = _add_month(cur)
    return out


def _get_date_range_from_request(request, default_months_back: int = 11):
    """
    Renvoie (start_date, end_date) en date.
    Par défaut : environ 12 mois jusqu'à aujourd'hui.
    """
    today = timezone.localdate()
    start = _parse_date(request.GET.get("start"))
    end = _parse_date(request.GET.get("end"))

    if end is None:
        end = today
    if start is None:
        start = today - timedelta(days=30 * (default_months_back + 1))

    if start > end:
        start, end = end, start

    return start, end


def _top_n_from_request(request, default=10, max_n=50):
    """Top N dans l'URL: ?top=5 (limité)."""
    try:
        n = int(request.GET.get("top", default))
    except Exception:
        n = default
    return max(1, min(n, max_n))


def _month_key(value):
    """
    TruncMonth peut renvoyer un date OU un datetime selon le champ.
    On convertit toujours vers date (1er jour du mois).
    """
    if value is None:
        return None
    if hasattr(value, "date"):  # datetime
        return value.date().replace(day=1)
    return value.replace(day=1)  # date


def _filter_range_for_field(qs, model_cls, field_name: str, start_date: date, end_date: date):
    """
    Filtre un QuerySet sur un champ date ou datetime sans casser.
    - DateField : __gte / __lte
    - DateTimeField : range de datetime (00:00 -> 23:59:59)
    """
    field = model_cls._meta.get_field(field_name)
    if isinstance(field, DateTimeField):
        tz = timezone.get_current_timezone()
        start_dt = timezone.make_aware(datetime.combine(start_date, time.min), tz)
        end_dt = timezone.make_aware(datetime.combine(end_date, time.max), tz)
        return qs.filter(**{f"{field_name}__gte": start_dt, f"{field_name}__lte": end_dt})
    # DateField
    return qs.filter(**{f"{field_name}__gte": start_date, f"{field_name}__lte": end_date})


# ============================================================
# 12) Analyses / Statistiques
# ============================================================

@role_required(["stock"])
def analyse_stock(request):
    start_date, end_date = _get_date_range_from_request(request)

    # ✅ تثبيت Top = 5 (كما طلبت)
    top_n = 5

    stock_expr = ExpressionWrapper(
        F("stock_disponible") * F("prix_unitaire"),
        output_field=DecimalField(max_digits=12, decimal_places=2),
    )
    stock_valorise = Produit.objects.aggregate(
        total=Coalesce(Sum(stock_expr), 0, output_field=DecimalField(max_digits=12, decimal_places=2))
    )["total"]

    produits_rupture = Produit.objects.filter(stock_disponible=0)
    produits_critiques = Produit.objects.filter(stock_disponible__lt=5, stock_disponible__gt=0)

    top_sorties = (
        LigneCommande.objects
        .filter(
            commande__statut="validée",   # ⚠️ تأكد أن القيمة بالضبط هي الموجودة في DB
            commande__date_commande__gte=start_date,
            commande__date_commande__lte=end_date,
        )
        .values("produit__nom")
        .annotate(qte=Coalesce(Sum("quantite"), 0))
        .order_by("-qte")[:top_n]
    )

    # ✅ تجهيز بيانات الرسم
    labels = [x["produit__nom"] for x in top_sorties]
    values = [int(x["qte"]) for x in top_sorties]

    return render(request, "commercial/analyse_stock.html", {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "top_n": top_n,

        "stock_valorise": stock_valorise,
        "nb_produits": Produit.objects.count(),
        "nb_rupture": produits_rupture.count(),
        "nb_critiques": produits_critiques.count(),
        "produits_rupture": produits_rupture,
        "produits_critiques": produits_critiques,

        # ✅ للـ Chart.js
        "top_sorties_labels": json.dumps(labels, ensure_ascii=False),
        "top_sorties_values": json.dumps(values),
    })


# ============================================================
# 13) API Stats (Charts)
# ============================================================

@role_required(["commercial", "comptable", "stock"])
def ca_mensuel_data(request):
    start_date, end_date = _get_date_range_from_request(request)

    ligne_total = ExpressionWrapper(
        F("quantite") * F("prix"),
        output_field=DecimalField(max_digits=12, decimal_places=2),
    )

    qs = (
        LigneCommande.objects
        .filter(
            commande__statut="validée",
            commande__date_commande__gte=start_date,  # ✅
            commande__date_commande__lte=end_date,    # ✅
        )
        .annotate(mois=TruncMonth("commande__date_commande"))
        .values("mois")
        .annotate(ca=Coalesce(Sum(ligne_total), 0, output_field=DecimalField(max_digits=12, decimal_places=2)))
        .order_by("mois")
    )

    ca_map = {}
    for row in qs:
        key = _month_key(row.get("mois"))
        if key:
            ca_map[key] = float(row.get("ca") or 0)

    months = _months_between(start_date, end_date)

    return JsonResponse({
        "labels": [m.strftime("%b %Y") for m in months],
        "data": [ca_map.get(m, 0.0) for m in months],
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
    })


@role_required(["commercial", "comptable", "stock"])
def top_clients_data(request):
    start_date, end_date = _get_date_range_from_request(request)
    top_n = _top_n_from_request(request, default=10)

    ligne_total = ExpressionWrapper(
        F("quantite") * F("prix"),
        output_field=DecimalField(max_digits=12, decimal_places=2),
    )

    clients = (
        LigneCommande.objects
        .filter(
            commande__statut="validée",
            commande__date_commande__gte=start_date,  # ✅
            commande__date_commande__lte=end_date,    # ✅
        )
        .values("commande__client__raison_sociale")
        .annotate(ca=Coalesce(Sum(ligne_total), 0, output_field=DecimalField(max_digits=12, decimal_places=2)))
        .order_by("-ca")[:top_n]
    )

    return JsonResponse({
        "labels": [c["commande__client__raison_sociale"] for c in clients],
        "data": [float(c["ca"] or 0) for c in clients],
        "top": top_n,
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
    })


@role_required(["commercial", "stock", "comptable"])
def top_produits_data(request):
    start_date, end_date = _get_date_range_from_request(request)
    top_n = _top_n_from_request(request, default=5)

    produits = (
        LigneCommande.objects
        .filter(
            commande__statut="validée",
            commande__date_commande__gte=start_date,  # ✅
            commande__date_commande__lte=end_date,    # ✅
        )
        .values("produit__nom")
        .annotate(qte=Coalesce(Sum("quantite"), 0))
        .order_by("-qte")[:top_n]
    )

    return JsonResponse({
        "labels": [p["produit__nom"] for p in produits],
        "data": [float(p["qte"] or 0) for p in produits],
        "top": top_n,
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
    })


@role_required(["commercial", "stock", "comptable"])
def commandes_statut_data(request):
    """
    Répartition des statuts : brouillon / préparée / confirmée / validée / annulée
    Sur la période.
    """
    start_date, end_date = _get_date_range_from_request(request)

    qs = Commande.objects.filter(
        date_commande__gte=start_date,  # ✅ DateField direct
        date_commande__lte=end_date,
    )

    labels = ["brouillon", "préparée", "confirmée", "validée", "annulée"]
    data = [qs.filter(statut=s).count() for s in labels]

    return JsonResponse({
        "labels": labels,
        "data": data,
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
    })


@role_required(["commercial", "stock", "comptable"])
def paiements_mensuels_data(request):
    """
    Somme des paiements par mois sur la période.
    Robuste si date_paiement est DateField OU DateTimeField.
    """
    start_date, end_date = _get_date_range_from_request(request)

    qs = Paiement.objects.all()
    qs = _filter_range_for_field(qs, Paiement, "date_paiement", start_date, end_date)

    qs = (
        qs.annotate(mois=TruncMonth("date_paiement"))
          .values("mois")
          .annotate(total=Coalesce(Sum("montant"), 0))
          .order_by("mois")
    )

    pay_map = {}
    for row in qs:
        key = _month_key(row.get("mois"))
        if key:
            pay_map[key] = float(row.get("total") or 0)

    months = _months_between(start_date, end_date)

    return JsonResponse({
        "labels": [m.strftime("%b %Y") for m in months],
        "data": [pay_map.get(m, 0.0) for m in months],
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
    })


@role_required(["commercial", "stock", "comptable"])
def stats_kpi_data(request):
    """
    KPIs pour la page statistiques avancées.
    Champs attendus côté JS:
      - ca_total
      - ca_mois
      - nb_preparees
      - nb_validees
      - panier_moyen
    """
    start_date, end_date = _get_date_range_from_request(request)

    ligne_total = ExpressionWrapper(
        F("quantite") * F("prix"),
        output_field=DecimalField(max_digits=12, decimal_places=2),
    )

    # CA total sur période (validées)
    lignes_qs = LigneCommande.objects.filter(
        commande__statut="validée",
        commande__date_commande__gte=start_date,  # ✅
        commande__date_commande__lte=end_date,    # ✅
    )

    ca_total = lignes_qs.aggregate(
        total=Coalesce(Sum(ligne_total), 0, output_field=DecimalField(max_digits=12, decimal_places=2))
    )["total"]

    # CA du mois courant (validées)
    today = timezone.localdate()
    lignes_mois = LigneCommande.objects.filter(
        commande__statut="validée",
        commande__date_commande__year=today.year,
        commande__date_commande__month=today.month,
    )
    ca_mois = lignes_mois.aggregate(
        total=Coalesce(Sum(ligne_total), 0, output_field=DecimalField(max_digits=12, decimal_places=2))
    )["total"]

    # Commandes sur période
    commandes_period = Commande.objects.filter(
        date_commande__gte=start_date,
        date_commande__lte=end_date,
    )

    nb_preparees = commandes_period.filter(statut="préparée").count()
    nb_validees = commandes_period.filter(statut="validée").count()

    # Panier moyen (sur validées période)
    panier_moyen = 0
    if nb_validees > 0:
        try:
            panier_moyen = float(ca_total or 0) / nb_validees
        except Exception:
            panier_moyen = 0

    return JsonResponse({
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
        "ca_total": float(ca_total or 0),
        "ca_mois": float(ca_mois or 0),
        "nb_preparees": nb_preparees,
        "nb_validees": nb_validees,
        "panier_moyen": float(panier_moyen or 0),
    })

@role_required(["commercial", "stock", "comptable"])
def statistiques_avances(request):
    """
    Page UI : Statistiques avancées.
    Cette page affiche des graphiques (alimentés par les APIs JSON).
    """
    start_date, end_date = _get_date_range_from_request(request)

    return render(request, "commercial/statistiques_avances.html", {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "top_default": 5,
    })
