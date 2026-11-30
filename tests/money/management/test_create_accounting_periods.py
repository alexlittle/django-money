import datetime
from io import StringIO

from django.core.management import CommandError, call_command
from django.test import TestCase
from django.utils import timezone

from money.models import AccountingPeriod


class CreateAccountingPeriodsCommandTests(TestCase):
    def setUp(self):
        # Remove the periods seeded by migration 0010_add_quarters
        AccountingPeriod.objects.all().delete()

    @staticmethod
    def run_command(*args):
        out = StringIO()
        call_command("create_accounting_periods", *args, stdout=out, no_color=True)
        return out.getvalue().splitlines()

    @staticmethod
    def aware(*args):
        return timezone.make_aware(datetime.datetime(*args))

    def test_creates_four_quarters_with_expected_dates(self):
        self.run_command("2025")

        periods = AccountingPeriod.objects.order_by("start_date").values_list(
            "title", "start_date", "end_date", "active"
        )

        self.assertEqual(
            list(periods),
            [
                ("2025 Q1", self.aware(2025, 1, 1), self.aware(2025, 3, 31, 23, 59, 59), True),
                ("2025 Q2", self.aware(2025, 4, 1), self.aware(2025, 6, 30, 23, 59, 59), True),
                ("2025 Q3", self.aware(2025, 7, 1), self.aware(2025, 9, 30, 23, 59, 59), True),
                ("2025 Q4", self.aware(2025, 10, 1), self.aware(2025, 12, 31, 23, 59, 59), True),
            ],
        )

    def test_dates_use_current_timezone(self):
        with timezone.override("Europe/Helsinki"):
            self.run_command("2025")

        q1 = AccountingPeriod.objects.get(title="2025 Q1")

        self.assertEqual(q1.start_date, datetime.datetime(2024, 12, 31, 22, 0, tzinfo=datetime.UTC))
        self.assertEqual(
            q1.end_date, datetime.datetime(2025, 3, 31, 20, 59, 59, tzinfo=datetime.UTC)
        )

    def test_reports_each_created_period(self):
        self.assertEqual(
            self.run_command("2025"),
            ["Created 2025 Q1", "Created 2025 Q2", "Created 2025 Q3", "Created 2025 Q4"],
        )

    def test_running_twice_does_not_create_duplicates(self):
        self.run_command("2025")

        lines = self.run_command("2025")

        self.assertEqual(AccountingPeriod.objects.count(), 4)
        self.assertEqual(
            lines, [f"Skipped 2025 Q{quarter} (already exists)" for quarter in range(1, 5)]
        )

    def test_existing_period_with_same_dates_is_left_unchanged(self):
        existing = AccountingPeriod.objects.create(
            title="Custom title",
            start_date=self.aware(2025, 4, 1),
            end_date=self.aware(2025, 6, 30, 23, 59, 59),
            active=False,
        )

        lines = self.run_command("2025")

        existing.refresh_from_db()
        self.assertEqual(existing.title, "Custom title")
        self.assertFalse(existing.active)
        self.assertEqual(AccountingPeriod.objects.count(), 4)
        self.assertIn("Skipped 2025 Q2 (already exists)", lines)

    def test_existing_period_with_same_title_but_different_dates_does_not_block_creation(self):
        AccountingPeriod.objects.create(
            title="2025 Q1",
            start_date=self.aware(2025, 1, 1),
            end_date=self.aware(2025, 3, 30),
        )

        lines = self.run_command("2025")

        self.assertIn("Created 2025 Q1", lines)
        self.assertEqual(AccountingPeriod.objects.filter(title="2025 Q1").count(), 2)

    def test_different_years_are_created_independently(self):
        self.run_command("2025")
        self.run_command("2026")

        self.assertEqual(AccountingPeriod.objects.count(), 8)
        self.assertEqual(AccountingPeriod.objects.filter(title__startswith="2026 ").count(), 4)

    def test_accepts_boundary_years(self):
        for year in (1900, 2200):
            with self.subTest(year=year):
                self.run_command(str(year))

                self.assertEqual(
                    AccountingPeriod.objects.filter(title__startswith=f"{year} ").count(), 4
                )

    def test_rejects_out_of_range_years(self):
        for year in (1899, 2201):
            with (
                self.subTest(year=year),
                self.assertRaisesMessage(CommandError, f"Invalid year: {year}"),
            ):
                self.run_command(str(year))

        self.assertFalse(AccountingPeriod.objects.exists())

    def test_rejects_non_integer_year(self):
        with self.assertRaisesMessage(CommandError, "invalid int value"):
            self.run_command("next-year")

        self.assertFalse(AccountingPeriod.objects.exists())

    def test_year_is_required(self):
        with self.assertRaisesMessage(CommandError, "year"):
            self.run_command()
