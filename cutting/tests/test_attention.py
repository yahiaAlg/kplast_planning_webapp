from django.contrib.auth.models import User
from django.test import TestCase

from core.models import Profile
from cutting.attention import admin_attention
from refdata.models import RegisterItem


class AttentionTests(TestCase):
    def test_only_the_administrator_is_notified(self) -> None:
        RegisterItem.objects.create(ref="V-99", source="s", conflicting="c", impact="i")
        admin = User.objects.create_superuser("a", password="x")
        planner = User.objects.create_user("p")
        planner.profile.role = Profile.Role.PLANNER
        self.assertEqual([i["count"] for i in admin_attention(admin)], [1])
        self.assertEqual(admin_attention(planner), [])
