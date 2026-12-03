from radio.providers.base import LLMResult
from radio.text.batched import DONE, write_in_batches


class Fake:
    def __init__(self, replies):
        self.replies, self.users = list(replies), []

    def complete(self, system, user, **kw):
        self.users.append(user)
        return LLMResult(text=self.replies.pop(0))


def test_batches_carry_what_is_written_and_stop_at_done():
    llm = Fake(["好的，下面是稿子。\n【第1段｜a】\n一\n\n【第2段｜b】\n二", f"【第3段｜c】\n三\n{DONE}", "不该被调用"])
    text = write_in_batches(llm, "sys", "材料", batch=2, stage="t")
    assert text.startswith("【第1段") and "下面是稿子" not in text and DONE not in text
    assert "【第3段" in text and len(llm.users) == 2
    assert "【第2段｜b】" in llm.users[1] and "第 3 到第 4 段" in llm.users[1]


def test_batches_stop_when_nothing_new_comes_back():
    llm = Fake(["【第1段｜a】\n一", "我写完了。"])
    assert write_in_batches(llm, "sys", "材料", batch=1, stage="t") == "【第1段｜a】\n一"
