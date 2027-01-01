"""
LLM-as-judge: a second model grades the answer, for what string matching can't see.

    backed       is every claim in the answer stated in the passages it was given?
    correctness  does it agree with the reference answer? 1 to 5, with a written rubric

Each is one narrow question with a reason you can read (prompts/judge_*.yaml). The judge is not
the model that answers (JUDGE_MODEL), so no model marks its own work. It can still be wrong:
read some of its reasons before trusting the percentages.
"""

import re

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnableLambda
from langchain_core.utils.json import parse_json_markdown
from pydantic import BaseModel, Field

from app.generation.prompts import conversation_text, format_context, get_prompt
from app.providers.errors import provider_problem
from evals.dataset import Example


class Claim(BaseModel):
    claim: str
    supported: bool


class Claims(BaseModel):
    """The faithfulness judge's reply."""

    claims: list[Claim] = Field(description="Every factual claim in the answer")


class Rating(BaseModel):
    """The correctness judge's reply."""

    reason: str = Field(description="One short sentence")
    score: int = Field(ge=1, le=5)


def ask_judge(llm: BaseChatModel, prompt_name: str, schema: type[BaseModel], **inputs):
    """prompt → judge model → schema. JSON-schema output on Gemini; a JSON parser for
    models without it (the fakes in the tests)."""
    prompt = get_prompt(prompt_name)
    try:
        chain = prompt | llm.with_structured_output(schema, method="json_schema")
    except NotImplementedError:
        chain = prompt | llm | StrOutputParser() | RunnableLambda(
            lambda text: schema.model_validate(parse_json_markdown(text)))
    return chain.invoke(inputs)


def judge_answer(llm: BaseChatModel, example: Example, result: dict,
                 documents: list[Document]) -> dict:
    """The verdicts on one answer. Nothing for a handoff: there is no answer to judge.

    An unreadable verdict becomes a note, never a pass or a fail. When the model can't be reached
    the error goes up: the run waits, or stops and can be resumed."""
    if result.get("outcome") != "answered":
        return {}
    question = example.question
    if example.history:
        question = f"{conversation_text(example.turns)}\n{question}"
    verdict: dict = {}
    try:
        claims = ask_judge(llm, "judge_faithfulness", Claims, question=question,
                           context=format_context(documents), answer=result["answer"]).claims
        verdict["unsupported"] = [c.claim for c in claims if not c.supported]
        if example.outcome == "answered":
            rated = ask_judge(llm, "judge_correctness", Rating, question=question,
                              reference=example.reference, answer=result["answer"])
            verdict |= {"rating": rated.score, "reason": rated.reason}
    except ValueError as error:  # also pydantic's
        if provider_problem(error):
            raise
        verdict["judge_error"] = re.sub(r"\s+", " ", str(error))[:200]
    return verdict
