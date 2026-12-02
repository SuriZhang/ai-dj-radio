"""Word lists for rule checks (from experiments/metrics.py, E1–E4)."""

CLICHES = ["每一个", "每个人", "愿你", "愿每", "总会", "都会好", "终将", "生活总",
           "你一定", "此刻的你", "你现在是不是", "你是不是也", "正在路上的你", "屏幕前", "收音机前的你",
           "亲爱的", "宝贝", "朋友们", "听众朋友", "你知道吗", "温暖", "治愈", "陪伴",
           "我不问", "只问一件", "帮我问问", "告诉我一声"]

# things TTS reads badly (writer skill appendix 6 + tts-findings); markers are stripped before this
TTS_UNFRIENDLY = ["嗯", "……", "（", "(", "@", "哈，"]

# never in-show (AI label lives only in publish metadata)
AI_DISCLOSURE = ["AI", "人工智能", "机器人主持", "虚拟主播", "语音合成"]
