"""Pinned local NLI model for triage of high-similarity paraphrases."""
from functools import lru_cache
from threading import Lock

MODEL = "cross-encoder/nli-MiniLM2-L6-H768"
REVISION = "b95119ce93d3e065de6214e38cd4a97b0f2f2c6d"
lock = Lock()


@lru_cache(maxsize=1)
def load():
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    for offline in (True, False):
        options = dict(revision=REVISION, local_files_only=offline, trust_remote_code=False)
        try:
            tokenizer = AutoTokenizer.from_pretrained(MODEL, **options)
            model = AutoModelForSequenceClassification.from_pretrained(
                MODEL, use_safetensors=True, **options)
            return tokenizer, model.eval()
        except (ValueError, OSError):
            if not offline:
                raise


def contradiction(premise, hypothesis):
    """Require evidence of conflict in both directions, abstaining on long text."""
    import torch
    with lock, torch.inference_mode():
        tokenizer, model = load()
        inputs = tokenizer([premise, hypothesis], [hypothesis, premise],
                           padding=True, truncation=False, return_tensors="pt")
        if inputs["input_ids"].shape[1] > 512:
            return False
        probs = model(**inputs).logits.softmax(dim=-1)
        return bool(probs[:, model.config.label2id["contradiction"]].min().item() >= .90)
