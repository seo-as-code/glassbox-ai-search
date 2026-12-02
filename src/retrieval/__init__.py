"""Controlled Retrieval: the Lab's own experimental retrievers and their evaluation instrument.

Implements ``docs/CONTROLLED_RETRIEVAL_SPECIFICATION.md`` (Gate G4) and nothing else.
Everything here belongs to pipeline B of the Diagnostic Lab (``docs/EPISTEMIC_CHARTER.md``):

    Controlled Retrieval != Answer Engine retrieval.   Lab observation != internal mechanism
    of any Answer Engine.

No value computed by this package is a statement about the retrieval, embeddings, index,
query rewriting, ranking or context selection of ChatGPT, Gemini, Perplexity or any other
Answer Engine. No parameter, model, ``K``, threshold, metric, gain, peer set or ``pi`` is
chosen here: each is fixed by the specification, and a change after any evaluation result
exists is a new experimental configuration (specification 8.1).

The package is importable without any machine-learning dependency: the dense encoder imports
its libraries lazily and is the only component that needs them (ENV-1, specification 10.1).
"""
