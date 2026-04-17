"""Agent implementations. Each has Input/Output schemas and a run() method."""
import os
from typing import Any, Dict

from workflow.schemas import (
    SummarizerInput, SummarizerOutput,
    ClassifierInput, ClassifierOutput,
    ExtractorInput, ExtractorOutput,
    RouterInput, RouterOutput,
)


class BaseAgent:
    node_type: str = "base"
    input_schema = None
    output_schema = None

    def __init__(self, mock_mode: bool = True):
        self.mock_mode = mock_mode

    def run(self, input_data: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError


class SummarizerAgent(BaseAgent):
    node_type = "summarizer"
    input_schema = SummarizerInput
    output_schema = SummarizerOutput

    def run(self, input_data, config):
        parsed = SummarizerInput(**input_data, **{k: v for k, v in config.items() if k not in input_data})
        text = parsed.text
        max_words = parsed.max_words
        words = text.split()
        if self.mock_mode or not os.getenv("OPENAI_API_KEY"):
            summary = " ".join(words[:max_words])
            if len(words) > max_words:
                summary += "..."
        else:
            from openai import OpenAI
            client = OpenAI()
            resp = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user",
                           "content": f"Summarize in at most {max_words} words:\n\n{text}"}],
            )
            summary = resp.choices[0].message.content.strip()
        return SummarizerOutput(summary=summary, word_count=len(summary.split())).model_dump()


class ClassifierAgent(BaseAgent):
    node_type = "classifier"
    input_schema = ClassifierInput
    output_schema = ClassifierOutput

    def run(self, input_data, config):
        merged = {**input_data, **{k: v for k, v in config.items() if k not in input_data}}
        parsed = ClassifierInput(**merged)
        if self.mock_mode or not os.getenv("OPENAI_API_KEY"):
            # Simple keyword scoring
            lower = parsed.text.lower()
            scores = {}
            for lbl in parsed.labels:
                scores[lbl] = sum(1 for w in lbl.lower().split() if w in lower) or 0.1
            best = max(scores, key=scores.get)
            conf = min(scores[best] / sum(scores.values()), 0.99)
            return ClassifierOutput(label=best, confidence=conf).model_dump()
        from openai import OpenAI
        client = OpenAI()
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user",
                       "content": f"Classify into one of {parsed.labels}: {parsed.text}\n"
                                  "Respond with just the label."}],
        )
        label = resp.choices[0].message.content.strip()
        return ClassifierOutput(label=label, confidence=0.8).model_dump()


class ExtractorAgent(BaseAgent):
    node_type = "extractor"
    input_schema = ExtractorInput
    output_schema = ExtractorOutput

    def run(self, input_data, config):
        merged = {**input_data, **{k: v for k, v in config.items() if k not in input_data}}
        parsed = ExtractorInput(**merged)
        extracted = {}
        if self.mock_mode or not os.getenv("OPENAI_API_KEY"):
            # Stub extraction: look for "field: value" patterns, else empty
            for field in parsed.fields:
                import re
                m = re.search(rf"{re.escape(field)}\s*:\s*(.+?)(?:\n|$|,)", parsed.text, re.IGNORECASE)
                extracted[field] = m.group(1).strip() if m else ""
        else:
            from openai import OpenAI
            client = OpenAI()
            resp = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user",
                           "content": f"Extract these fields as JSON: {parsed.fields}\n\nText: {parsed.text}"}],
                response_format={"type": "json_object"},
            )
            import json
            extracted = json.loads(resp.choices[0].message.content)
            extracted = {k: str(v) for k, v in extracted.items() if k in parsed.fields}
        return ExtractorOutput(extracted=extracted).model_dump()


class RouterAgent(BaseAgent):
    node_type = "router"
    input_schema = RouterInput
    output_schema = RouterOutput

    def run(self, input_data, config):
        merged = {**input_data, **{k: v for k, v in config.items() if k not in input_data}}
        parsed = RouterInput(**merged)
        lower = parsed.text.lower()
        # Pick route whose name has the most word-overlap with text
        best, best_score = parsed.routes[0], -1
        for r in parsed.routes:
            score = sum(1 for w in r.lower().split() if w in lower)
            if score > best_score:
                best, best_score = r, score
        return RouterOutput(next=best, reason=f"Matched {best_score} keywords for '{best}'").model_dump()


AGENT_REGISTRY = {
    "summarizer": SummarizerAgent,
    "classifier": ClassifierAgent,
    "extractor": ExtractorAgent,
    "router": RouterAgent,
}
