from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class ShellTemplateTests(TestCase):
    def test_login_and_dashboard_render(self):
        self.assertContains(self.client.get(reverse("core:login")), 'id="nest"')
        self.client.force_login(User.objects.create_user("viewer"))
        response = self.client.get(reverse("cutting:dashboard"))
        self.assertContains(response, "Tableau de bord")
        self.assertNotContains(response, "Administration</h2>")
