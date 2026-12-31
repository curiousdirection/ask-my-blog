"""Articles and fake agents that more than one test file uses."""

from pydantic_ai import ModelResponse, RequestUsage, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from ask_my_blog.answer import build_agent, build_article_agent, build_knowledge_base_agent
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


def fake_agent(*answers, seen=None):
    """An agent whose model returns each answer in turn, as a call to the output tool."""
    queue = list(answers)

    def respond(messages, info: AgentInfo):
        if seen is not None:
            seen.append((messages, info))
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, queue.pop(0))],
            usage=USAGE,
        )

    agent = build_agent(ARTICLES)
    agent.model = FunctionModel(respond)
    return agent


def careers_agent(**kwargs):
    return fake_agent({"answer": " Because of my thesis. ", "sources": [CAREERS.url, CAREERS.url]}, **kwargs)


def knowledge_base_agent(*answers, seen):
    """Like fake_agent, for the knowledge-base version."""
    queue = list(answers)

    def respond(messages, info: AgentInfo):
        seen.append((messages, info))
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, queue.pop(0))], usage=USAGE)

    agent = build_knowledge_base_agent()
    agent.model = FunctionModel(respond)
    return agent


def article_agent(*answers, seen=None, finish_reason="stop"):
    """Like fake_agent, for the one-article version: the model answers in plain text."""
    queue = list(answers)

    def respond(messages, info: AgentInfo):
        if seen is not None:
            seen.append((messages, info))
        return ModelResponse(parts=[TextPart(queue.pop(0))], usage=USAGE, finish_reason=finish_reason)

    agent = build_article_agent()
    agent.model = FunctionModel(respond)
    return agent
