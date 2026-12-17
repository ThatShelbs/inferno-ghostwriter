"""One hand-made card per kind, and the post they are copied from, for tests, the gallery and demo answers."""

from __future__ import annotations

from inferno_ghostwriter.images.cards.specs import CardCallout, CardSpec, PromptBlock

TRAIN = '''import numpy as np
from sklearn.model_selection import TimeSeriesSplit
from sklearn.ensemble import HistGradientBoostingRegressor

def backtest(df, features, target="sales", folds=5):
    """Score a model on folds that never see the future."""
    splitter = TimeSeriesSplit(n_splits=folds, gap=7)
    scores = []
    for train_idx, test_idx in splitter.split(df):
        train, test = df.iloc[train_idx], df.iloc[test_idx]
        model = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05)
        model.fit(train[features], train[target])
        error = np.abs(model.predict(test[features]) - test[target])
        scores.append(error.mean() / test[target].mean())  # MAPE-ish, per fold
    return np.mean(scores), np.std(scores)'''

SESSION = """$ uv run pytest tests/unit -q
........................................................ [ 61%]
...................................                      [100%]
91 passed in 4.82s
$ uv run ruff check src tests
All checks passed!"""

SYSTEM_PROMPT = """You are a careful data analyst reviewing a pull request.
Read the diff and the test output, then answer in three parts:
- What changed, in one sentence a manager would understand.
- The riskiest line, quoted exactly, and why it is risky.
- One test that would have caught it.
If you are not sure, say "I am not sure" instead of guessing."""

USER_PROMPT = "Here is the diff: {diff}\nAnd the failing test: {test_output}"

SAMPLE_POST = f"""# Backtests that never peek

Random folds leak the future. Here is the backtest I use instead:

```python
{TRAIN}
```

{{{{image:img1}}}}

Run the suite before you trust a number:

```bash
{SESSION}
```

And the review prompt I paste into the model:

```prompt
{SYSTEM_PROMPT}

{USER_PROMPT}
```
"""

SAMPLES: dict[str, CardSpec] = {
    "code": CardSpec(
        card="code",
        title="backtest.py",
        language="python",
        lines=TRAIN.split("\n")[4:16],
        highlights=[3, 10],
        callouts=[
            CardCallout(line=3, text="A 7-day gap stops leakage", phrase="gap=7"),
            CardCallout(line=6, text="Train only on the past", phrase="train_idx"),
            CardCallout(line=10, text="Scale-free, so folds compare"),
        ],
        alt="A Python backtest function using TimeSeriesSplit with a seven-day gap between train and test folds.",
    ),
    "terminal": CardSpec(
        card="terminal",
        title="zsh",
        language="bash",
        lines=SESSION.split("\n"),
        highlights=[4],
        callouts=[CardCallout(line=4, text="Green before any number ships")],
        alt="A terminal running uv run pytest: 91 tests pass in under five seconds, then ruff reports no problems.",
    ),
    "prompt": CardSpec(
        card="prompt",
        title="Code review prompt",
        language="prompt",
        blocks=[PromptBlock(role="system", text=SYSTEM_PROMPT), PromptBlock(role="user", text=USER_PROMPT)],
        highlights=[1],
        phrases=["quoted exactly", '"I am not sure"'],
        callouts=[CardCallout(line=1, text="Permission to not know", phrase="I am not sure")],
        alt="A system prompt asking a model to review a pull request in three parts, and the user message that fills it.",
    ),
}


def sample(kind: str) -> CardSpec:
    return SAMPLES.get(kind, SAMPLES["code"]).model_copy(deep=True)
