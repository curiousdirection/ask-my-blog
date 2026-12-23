from textwrap import dedent

import numpy as np

from ask_my_blog.articles import Article
from ask_my_blog.vector_search import QUESTION_INSTRUCTION, VectorSearch

ARTICLE = Article(
    title="Pets",
    date="2020-01-01",
    url="https://learnitmyway.com/pets/",
    excerpt="",
    external_url=None,
    body=dedent("""\
        ## Cars

        I drive to work.

        ## Cats

        They sleep all day.

        ## Dogs

        They like walks.
        """),
)

# A small replacement for the model, so the tests need no download.
# Texts with a similar meaning have vectors that point in a similar direction.
VECTORS = {
    "## Cars\n\nI drive to work.\n\n": [0.0, 1.0],
    "## Cats\n\nThey sleep all day.\n\n": [1.0, 0.0],
    "## Dogs\n\nThey like walks.\n": [0.8, 0.6],
    QUESTION_INSTRUCTION + "do you have a kitten?": [1.0, 0.0],
}


def fake_embed(texts):
    return np.array([VECTORS[text] for text in texts])


def test_search_returns_the_closest_chunks_first():
    chunks = VectorSearch([ARTICLE], fake_embed).search("do you have a kitten?", top=8)

    assert [chunk.heading_path for chunk in chunks] == ["Cats", "Dogs", "Cars"]


def test_search_returns_at_most_top_chunks():
    chunks = VectorSearch([ARTICLE], fake_embed).search("do you have a kitten?", top=1)

    assert [chunk.heading_path for chunk in chunks] == ["Cats"]
