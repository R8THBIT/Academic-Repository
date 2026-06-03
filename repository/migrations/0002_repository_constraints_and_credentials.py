# Generated manually to add database safeguards, indexing, and the credential table.

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('repository', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='Credential',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=255)),
                ('issuer', models.CharField(blank=True, max_length=255)),
                ('credential_file', models.FileField(blank=True, null=True, upload_to='credentials/')),
                ('issued_at', models.DateField(blank=True, null=True)),
                ('owner', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='credentials', to='repository.facultyprofile')),
            ],
            options={
                'ordering': ['-issued_at', 'title'],
            },
        ),
        migrations.AlterModelOptions(
            name='coauthor',
            options={'ordering': ['name']},
        ),
        migrations.AlterModelOptions(
            name='dataset',
            options={'ordering': ['title']},
        ),
        migrations.AlterModelOptions(
            name='researchpaper',
            options={'ordering': ['-created_at', 'title']},
        ),
        migrations.AddIndex(
            model_name='dataset',
            index=models.Index(fields=['owner', 'title'], name='repo_ds_owner_title_idx'),
        ),
        migrations.AddIndex(
            model_name='researchpaper',
            index=models.Index(fields=['owner', '-created_at'], name='repo_rp_owner_created_idx'),
        ),
        migrations.AddIndex(
            model_name='researchpaper',
            index=models.Index(fields=['title'], name='repo_rp_title_idx'),
        ),
        migrations.AddIndex(
            model_name='credential',
            index=models.Index(fields=['owner', 'title'], name='repo_cr_owner_title_idx'),
        ),
        migrations.AddConstraint(
            model_name='coauthor',
            constraint=models.UniqueConstraint(fields=('paper', 'name', 'institution'), name='unique_coauthor_per_paper'),
        ),
    ]