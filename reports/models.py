from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


EXPORT_TYPE_CHOICES = (
    ('PDF', 'PDF'),
    ('EXCEL', 'Excel'),
)


class ReportExportLog(TimeStampedModel):
    report_name = models.CharField(max_length=100)
    exported_by = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True, blank=True)
    export_type = models.CharField(max_length=20, choices=EXPORT_TYPE_CHOICES)
    date_from = models.DateField(blank=True, null=True)
    date_to = models.DateField(blank=True, null=True)

    def __str__(self):
        return f"{self.report_name} - {self.export_type}"