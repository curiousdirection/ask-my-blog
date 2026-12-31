"""Articles and fake agents that more than one test file uses."""

from pydantic_ai import ModelResponse, RequestUsage, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from ask_my_blog.answer import build_article_agent
from ask_my_blog.articles import Article

CAREERS = Article(
    title="Why I changed careers",
    date="2016-08-10",
    url="https://learnitmyway.com/2016/08/10/why-i-changed-careers/",
    excerpt="",
    external_url=None,
    body="I liked the algorithm in my thesis.\n",
)
GATSBY = Article(
    title="Gatsby vs Hugo, a detailed comparison",
    date="2018-07-28",
    url="https://learnitmyway.com/gatsby-vs-hugo/",
    excerpt="",
    external_url="https://medium.freecodecamp.org/gatsby-vs-hugo",
    body="This article has been moved to Medium.\n",
)
ARTICLES = [CAREERS, GATSBY]
USAGE = RequestUsage(input_tokens=20, output_tokens=100, cache_read_tokens=25_000)


def article_agent(*answers, seen=None, finish_reason="stop"):
    """An agent whose model returns each answer in turn."""
    queue = list(answers)

    def respond(messages, info: AgentInfo):
        if seen is not None:
            seen.append((messages, info))
        return ModelResponse(parts=[TextPart(queue.pop(0))], usage=USAGE, finish_reason=finish_reason)

    agent = build_article_agent()
    agent.model = FunctionModel(respond)
    return agent
