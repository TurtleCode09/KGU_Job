from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('jobs', '0005_rename_tables_readable'),
    ]

    operations = [
        migrations.AddField(
            model_name='job',
            name='major_group',
            field=models.CharField(blank=True, choices=[('cntt', 'Công nghệ thông tin'), ('kinhte', 'Kinh tế - Quản trị - Kế toán'), ('marketing', 'Marketing - Truyền thông'), ('ngoaingu', 'Ngoại ngữ - Du lịch'), ('nongnghiep', 'Nông nghiệp - Thủy sản'), ('kythuat', 'Kỹ thuật - Xây dựng'), ('supham', 'Sư phạm - Giáo dục'), ('luat', 'Luật - Hành chính'), ('khac', 'Ngành khác')], db_index=True, default='', max_length=20, verbose_name='Ngành học phù hợp'),
        ),
    ]
