from django.http import HttpResponse, StreamingHttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import reverse

from bookmarks.middlewares import HeadMiddleware


class HeadMiddlewareTestCase(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_head_should_remove_body_and_keep_headers(self):
        middleware = HeadMiddleware(
            lambda request: HttpResponse(b"content", headers={"Content-Length": "7"})
        )

        response = middleware(self.factory.head("/"))

        self.assertEqual(b"", response.content)
        self.assertEqual("7", response["Content-Length"])

    def test_head_should_remove_streaming_body(self):
        middleware = HeadMiddleware(lambda request: StreamingHttpResponse([b"content"]))

        response = middleware(self.factory.head("/"))

        self.assertEqual(b"", b"".join(response.streaming_content))

    def test_get_should_keep_body(self):
        middleware = HeadMiddleware(lambda request: HttpResponse(b"content"))

        response = middleware(self.factory.get("/"))

        self.assertEqual(b"content", response.content)


class HeadLoginTestCase(TestCase):
    def test_head_content_length_should_match_get(self):
        get = self.client.get(reverse("login"))
        head = self.client.head(reverse("login"))

        self.assertEqual(200, head.status_code)
        self.assertEqual(get["Content-Length"], head["Content-Length"])
