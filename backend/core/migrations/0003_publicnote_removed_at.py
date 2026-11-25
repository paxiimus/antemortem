from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0002_user_contacts_alerted_at_user_nags_sent")]
    operations = [migrations.AddField("publicnote", "removed_at", models.DateTimeField(blank=True, null=True))]
