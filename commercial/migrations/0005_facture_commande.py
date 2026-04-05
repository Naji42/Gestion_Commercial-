from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("commercial", "0004_comptetreso_tiers_alter_commande_date_commande_and_more")]

    operations = [
        migrations.AddField(
            model_name="facture",
            name="commande",
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="facture",
                to="commercial.commande",
            ),
        )]
