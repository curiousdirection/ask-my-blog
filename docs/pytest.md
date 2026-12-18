# pytest

Version: 9.2.0

- `tmp_path` gives each test a new temporary directory as a `pathlib.Path`. ([How to use temporary directories and files in tests](https://docs.pytest.org/en/stable/how-to/tmp_path.html))
- `pytest.raises(..., match=...)` checks the error type and searches the message with a regular expression. ([pytest.raises](https://docs.pytest.org/en/stable/reference/reference.html#pytest-raises))
- `pytest.mark.skipif` skips a test when a condition is true. The real-blog test uses it when `BLOG_CONTENT_DIR` is not set. ([How to use skip and xfail](https://docs.pytest.org/en/stable/how-to/skipping.html))
