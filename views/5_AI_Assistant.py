import time

import streamlit as st

from core.assistant import answer_question
from ui_common import ai_banner, init_state, page_header, require_analysis

init_state()
a = require_analysis()
page_header("FILE 05 &nbsp;/&nbsp; <b>assistant</b>", "just <span class='dm-mark'>ask.</span>",
            "Answers come only from the uploaded documents and always cite their source. When the evidence is "
            "too weak, DocuMind says so. It never judges or recommends decisions about a specific employee.",
            photo="typing_hands.jpg", tag="cited answers")
ai_banner()

examples = ["What is the monthly lunch allowance?", "How many days in advance must leave requests be submitted?",
            "How many days per week can employees work remotely?", "Does the company pay for MBA tuition?"]
pick = st.pills("Try a question", examples, selection_mode="single")

for msg in st.session_state.chat:
    with st.chat_message(msg["role"], avatar=":material/person:" if msg["role"] == "user" else ":material/smart_toy:"):
        st.markdown(msg["text"])

q = st.chat_input("Ask about the documents...") or pick
if q and (not st.session_state.chat or st.session_state.chat[-1].get("q") != q):
    st.session_state.chat.append({"role": "user", "text": q})
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown(q)
    ans = answer_question(q, a.chunks, a.docs, a.retriever, a.llm if a.llm.enabled else None)
    if ans.refused or ans.abstained:
        text = ans.text
    else:
        cites = "\n".join(f"- \"{c.quote}\" — **{c.doc_name}**, {c.location()}" for c in ans.citations)
        text = f"{ans.text}\n\n**Citations:**\n{cites}"
        cited = {c.quote for c in ans.citations}
        clashes = [f for f in a.findings if f.category in ("contradiction", "needs_review")
                   and cited & {e.quote for e in f.evidence}]
        for f in clashes[:2]:
            other = next(e for e in f.evidence if e.quote not in cited)
            text += (f"\n\n:orange[Note ({f.finding_id}): \"{other.doc_name}\" says something different: "
                     f"\"{other.quote}\". The answer above may not be the rule that applies.]")
    text += f"\n\n:gray-badge[{'extractive' if ans.mode == 'extractive' else ans.mode}]"
    st.session_state.chat.append({"role": "assistant", "text": text, "q": q})
    with st.chat_message("assistant", avatar=":material/smart_toy:"):
        plain = ans.text.split("\n\nSource:")[0]

        def words():  # display effect only: the answer is already complete
            for w in plain.split(" "):
                yield w + " "
                time.sleep(0.018)

        st.write_stream(words())
        st.markdown(text[len(plain):] if text.startswith(plain) else text)
