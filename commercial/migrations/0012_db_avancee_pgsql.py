from django.db import migrations

SQL = r"""
-- COLLE ICI TON SQL COMPLET (celui qui crée fonctions + triggers)
"""

class Migration(migrations.Migration):

 dependencies = [
    ("commercial", "0008_alter_commande_statut_demande_alter_paiement_mode_and_more")]

operations = [
        migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
