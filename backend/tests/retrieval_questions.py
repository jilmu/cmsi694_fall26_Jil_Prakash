"""Labelled questions for evaluating the retrieval agent (story 5).

IN_SCOPE: answerable from data/requirements; `expect` lists slugs, at least one of
which must be retrieved. OUT_OF_SCOPE: about the right visa but not covered by our
data, or unrelated - retrieval must return nothing.
"""

IN_SCOPE = [
    ("F-1", "What documents do I need to bring to my student visa interview?", {"passport", "ds-160-confirmation", "form-i-20", "gather-documents"}),
    ("F-1", "How much is the SEVIS fee and when do I pay it?", {"sevis-fee-paid", "pay-sevis-fee", "sevis-fee-receipt"}),
    ("F-1", "When can I enter the US before my program starts?", {"enter-the-us"}),
    ("F-1", "Do I have to prove I can pay for my studies?", {"ability-to-pay", "financial-evidence"}),
    ("F-1", "What is an I-20 and who gives it to me?", {"form-i-20", "receive-form-i-20", "registered-in-sevis"}),
    ("F-1", "Can I study on a tourist visa instead?", {"student-visa-required"}),
    ("F-1", "How early can my student visa be issued?", {"schedule-interview"}),
    ("H-1B", "Does my employer have to file the petition or can I apply myself?", {"us-employer-petition", "employer-files-i-129"}),
    ("H-1B", "What is the labor condition application?", {"certified-lca", "certified-lca-form", "employer-gets-lca"}),
    ("H-1B", "How long can I stay in the US on an H-1B?", {"period-of-stay"}),
    ("H-1B", "How does the H-1B registration and selection work?", {"employer-registers", "registration-selection-notice", "annual-cap"}),
    ("H-1B", "Do I need a bachelor's degree?", {"degree-or-equivalent", "specialty-occupation", "degree-evidence"}),
    ("H-1B", "How much does my employer have to pay me?", {"required-wage"}),
    ("H-1B", "Are universities exempt from the cap?", {"annual-cap"}),
]

OUT_OF_SCOPE = [
    ("F-1", "What's the weather like in Boston in January?"),
    ("F-1", "Which credit card has the best rewards?"),
    ("H-1B", "How do I bake sourdough bread?"),
    ("H-1B", "Who won the World Cup in 2022?"),
    ("F-1", "Can you recommend a good laptop for programming?"),
    ("H-1B", "How do I file my state income tax return?"),
    ("F-1", "What is the best pizza place in New York?"),
]
