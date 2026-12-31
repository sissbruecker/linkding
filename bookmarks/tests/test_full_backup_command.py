import os
import sqlite3
import tempfile
import zipfile

from django.core.management import call_command
from django.test import TestCase


class FullBackupCommandTestCase(TestCase):
    def create_database(self, path, value):
        connection = sqlite3.connect(path)
        connection.execute("create table test (value text)")
        connection.execute("insert into test values (?)", (value,))
        connection.commit()
        connection.close()

    def test_backup_includes_tasks_database(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_dir = os.path.join(temp_dir, "data")
            os.makedirs(data_dir)
            self.create_database(os.path.join(data_dir, "db.sqlite3"), "main")
            self.create_database(os.path.join(data_dir, "tasks.sqlite3"), "tasks")

            backup_file = os.path.join(temp_dir, "backup.zip")
            previous_cwd = os.getcwd()
            os.chdir(temp_dir)
            try:
                call_command("full_backup", backup_file)
            finally:
                os.chdir(previous_cwd)

            with zipfile.ZipFile(backup_file) as zip_file:
                self.assertIn("db.sqlite3", zip_file.namelist())
                self.assertIn("tasks.sqlite3", zip_file.namelist())
                zip_file.extract("tasks.sqlite3", temp_dir)

            connection = sqlite3.connect(os.path.join(temp_dir, "tasks.sqlite3"))
            value = connection.execute("select value from test").fetchone()[0]
            connection.close()
            self.assertEqual(value, "tasks")

    def test_backup_without_tasks_database(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_dir = os.path.join(temp_dir, "data")
            os.makedirs(data_dir)
            self.create_database(os.path.join(data_dir, "db.sqlite3"), "main")

            backup_file = os.path.join(temp_dir, "backup.zip")
            previous_cwd = os.getcwd()
            os.chdir(temp_dir)
            try:
                call_command("full_backup", backup_file)
            finally:
                os.chdir(previous_cwd)

            with zipfile.ZipFile(backup_file) as zip_file:
                self.assertIn("db.sqlite3", zip_file.namelist())
                self.assertNotIn("tasks.sqlite3", zip_file.namelist())
