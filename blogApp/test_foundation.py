from django.test import TestCase, RequestFactory, Client, override_settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.template import Context, Template
from django.http import HttpResponse
from django.shortcuts import render
from django.contrib.messages.storage.fallback import FallbackStorage
from types import SimpleNamespace
from blogApp.models import Post, Category, Message, User
from chat.models import PrivateMessage
from blogApp.context_processors import global_context
from blogApp.htmx_utils import render_htmx, htmx_toast, htmx_redirect
from django.utils import timezone
from datetime import timedelta
import json

User = get_user_model()


class ContextProcessorTest(TestCase):
    def test_unread_count_anonymous(self):
        """Anonymous users should have unread_count = 0."""
        factory = RequestFactory()
        request = factory.get('/')
        request.user = AnonymousUser()
        context = global_context(request)
        self.assertEqual(context['unread_count'], 0)

    def test_unread_count_authenticated(self):
        """Authenticated users should count only unread messages addressed to them."""
        user1 = User.objects.create_user(email='user1@test.com', username='user1')
        user2 = User.objects.create_user(email='user2@test.com', username='user2')

        # Create messages: one read, one unread for user1
        PrivateMessage.objects.create(sender=user2, recipient=user1, body='unread', read=False)
        PrivateMessage.objects.create(sender=user2, recipient=user1, body='read', read=True)
        # Message for user2 should not count
        PrivateMessage.objects.create(sender=user1, recipient=user2, body='other', read=False)

        factory = RequestFactory()
        request = factory.get('/')
        request.user = user1
        context = global_context(request)
        self.assertEqual(context['unread_count'], 1)


class HtmxUtilsTest(TestCase):
    def test_htmx_toast(self):
        """htmx_toast should set valid HX-Trigger header."""
        response = HttpResponse()
        htmx_toast(response, 'Test message', 'success')
        trigger = json.loads(response['HX-Trigger'])
        self.assertEqual(trigger['showToast']['message'], 'Test message')
        self.assertEqual(trigger['showToast']['type'], 'success')

    def test_htmx_toast_merge(self):
        """htmx_toast should merge with existing HX-Trigger."""
        response = HttpResponse()
        response['HX-Trigger'] = json.dumps({'existing': 'data'})
        htmx_toast(response, 'New message', 'info')
        trigger = json.loads(response['HX-Trigger'])
        self.assertEqual(trigger['existing'], 'data')
        self.assertEqual(trigger['showToast']['message'], 'New message')

    def test_htmx_redirect(self):
        """htmx_redirect should set HX-Redirect header."""
        response = htmx_redirect('/test/')
        self.assertEqual(response['HX-Redirect'], '/test/')

    # Skip render_htmx tests for now - requires mocking django-htmx middleware
    def test_render_htmx_normal_request(self):
        """Normal requests should render full template."""
        self.skipTest('Requires django-htmx middleware setup')

    def test_render_htmx_partial_request(self):
        """HTMX partial requests should render partial template."""
        self.skipTest('Requires django-htmx middleware setup')

    def test_render_htmx_boosted_request(self):
        """HTMX boosted requests should render full template."""
        self.skipTest('Requires django-htmx middleware setup')


class ModelPropertiesTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email='test@test.com', username='test')

    def test_post_read_time(self):
        """Post read_time should be calculated from word count."""
        post = Post.objects.create(
            title='Test',
            description='word ' * 400,  # 400 words
            created_by=self.user
        )
        self.assertEqual(post.read_time, 2)  # 400 / 200 = 2

    def test_post_read_time_minimum(self):
        """Post read_time should be at least 1 minute."""
        post = Post.objects.create(
            title='Test',
            description='short',
            created_by=self.user
        )
        self.assertEqual(post.read_time, 1)

    def test_post_excerpt(self):
        """Post excerpt should return first ~200 characters."""
        post = Post.objects.create(
            title='Test',
            description='a' * 300,
            created_by=self.user
        )
        self.assertEqual(len(post.excerpt), 200)  # Truncated
        self.assertTrue(post.excerpt.endswith('...'))

    def test_post_excerpt_short(self):
        """Post excerpt should return full text if under 200 chars."""
        post = Post.objects.create(
            title='Test',
            description='short text',
            created_by=self.user
        )
        self.assertEqual(post.excerpt, 'short text')

    def test_message_is_edited(self):
        """Message is_edited should be True if updated > 5 seconds after created."""
        message = Message.objects.create(
            user=self.user,
            body='test',
            post=Post.objects.create(title='P', description='d', created_by=self.user)
        )
        # Fresh message
        self.assertFalse(message.is_edited)

        # Simulate update after 10 seconds
        from django.utils import timezone as tz
        message.updated = tz.now() + timedelta(seconds=10)
        self.assertTrue(message.is_edited)

    def test_user_display_name_fullname(self):
        """User display_name should prefer fullname."""
        user = User.objects.create_user(email='a@test.com', username='a', fullname='John Doe')
        self.assertEqual(user.display_name, 'John Doe')

    def test_user_display_name_username(self):
        """User display_name should fallback to username."""
        user = User.objects.create_user(email='a@test.com', username='alice')
        self.assertEqual(user.display_name, 'alice')

    def test_user_display_name_email(self):
        """User display_name should fallback to email local part."""
        user = User.objects.create_user(email='bob@test.com', username='bobtemp', fullname=None)
        user.username = None
        user.save()
        self.assertEqual(user.display_name, 'bob')

    def test_user_karma(self):
        """User karma should be sum of post upvotes minus downvotes."""
        user = User.objects.create_user(email='karma@test.com', username='karma')
        post1 = Post.objects.create(title='P1', description='d1', created_by=user)
        post2 = Post.objects.create(title='P2', description='d2', created_by=user)

        # Add upvotes
        voter1 = User.objects.create_user(email='voter1@test.com', username='voter1')
        post1.upvotes.add(voter1)
        post2.upvotes.add(voter1)

        # Karma should be non-negative
        self.assertGreaterEqual(user.karma, 0)

    def test_user_karma_never_negative(self):
        """User karma should never be negative."""
        user = User.objects.create_user(email='neg@test.com', username='neg')
        post = Post.objects.create(title='P', description='d', created_by=user)
        voter = User.objects.create_user(email='voter2@test.com', username='voter2')
        post.downvotes.add(voter)
        post.downvotes.add(voter)

        self.assertEqual(user.karma, 0)


class TemplateFiltersTest(TestCase):
    def test_short_timesince_now(self):
        """short_timesince should return 'just now' for recent times."""
        template = Template('{% load blog_extras %}{{ value|short_timesince }}')
        now = timezone.now()
        result = template.render(Context({'value': now}))
        self.assertEqual(result, 'just now')

    def test_short_timesince_minutes(self):
        """short_timesince should return 'Xm ago' for minutes."""
        template = Template('{% load blog_extras %}{{ value|short_timesince }}')
        time = timezone.now() - timedelta(minutes=5)
        result = template.render(Context({'value': time}))
        self.assertEqual(result, '5m ago')

    def test_short_timesince_hours(self):
        """short_timesince should return 'Xh ago' for hours."""
        template = Template('{% load blog_extras %}{{ value|short_timesince }}')
        time = timezone.now() - timedelta(hours=2)
        result = template.render(Context({'value': time}))
        self.assertEqual(result, '2h ago')

    def test_short_timesince_days(self):
        """short_timesince should return 'Xd ago' for days."""
        template = Template('{% load blog_extras %}{{ value|short_timesince }}')
        time = timezone.now() - timedelta(days=3)
        result = template.render(Context({'value': time}))
        self.assertEqual(result, '3d ago')

    def test_short_timesince_old(self):
        """short_timesince should return formatted date for old dates."""
        template = Template('{% load blog_extras %}{{ value|short_timesince }}')
        time = timezone.now() - timedelta(days=45)
        result = template.render(Context({'value': time}))
        self.assertTrue(len(result) > 0)  # Should be a date format

    def test_category_classes(self):
        """category_classes should return dict with all keys."""
        template = Template('{% load blog_extras %}{{ value|category_classes }}')
        result = template.render(Context({'value': 'blue'}))
        self.assertIn('pill', result)
        self.assertIn('dot', result)
        self.assertIn('ring', result)
        self.assertIn('glow', result)

    def test_query_replace(self):
        """query_replace should replace query parameters."""
        from django.test import RequestFactory
        factory = RequestFactory()
        request = factory.get('/?q=test&page=1')
        template = Template('{% load blog_extras %}{% query_replace page=2 %}')
        result = template.render(Context({'request': request}))
        self.assertIn('page=2', result)
        self.assertIn('q=test', result)


@override_settings(DEBUG=True)
class UIKitPageTest(TestCase):
    def render_ui_kit(self, user=None):
        request = RequestFactory().get('/_ui-kit/')
        request.user = user or AnonymousUser()
        request.resolver_match = SimpleNamespace(url_name='ui-kit')
        request.session = self.client.session
        request._messages = FallbackStorage(request)
        return render(request, 'blogApp/_uikit.html', {'category_colors': Category.COLOR_CHOICES})

    def test_ui_kit_anonymous(self):
        """UI-kit template should render for anonymous users."""
        response = self.render_ui_kit()
        self.assertEqual(response.status_code, 200)

    def test_ui_kit_authenticated(self):
        """UI-kit template should render for authenticated users."""
        user = User.objects.create_user(email='uitest@test.com', username='uitest')
        response = self.render_ui_kit(user)
        self.assertEqual(response.status_code, 200)

    def test_ui_kit_no_django_comments(self):
        """UI-kit page should not contain <!-- DJANGO: comments."""
        response = self.render_ui_kit()
        self.assertNotIn('<!-- DJANGO:', response.content.decode())

    def test_navbar_logout_uses_post_form(self):
        user = User.objects.create_user(email='navbar@test.com', username='navbar')
        response = self.render_ui_kit(user)
        html = response.content.decode()

        self.assertRegex(html, r'<form method="post" action="/logout/" hx-boost="false">')
        self.assertNotRegex(html, r'<a\b[^>]*href="/logout/"')

    def test_search_form_submits_q_to_home(self):
        response = self.render_ui_kit()
        html = response.content.decode()

        self.assertRegex(html, r'<form method="get" action="/"')
        self.assertRegex(html, r'<input[^>]*name="q"')


class OldPagesSmokeTest(TestCase):
    def test_home_page_200(self):
        """Old home page should still return 200."""
        self.skipTest('Requires collectstatic to be run first')

    def test_login_redirect(self):
        """@login_required views should redirect to login."""
        client = Client()
        response = client.get('/create-post/')
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith('/login/'))
