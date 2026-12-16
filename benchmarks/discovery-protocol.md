# Search evaluation protocol

Freeze [the questions](discovery.csv) and this decision rule before changing
ranking or documentation. Use only the four standalone public source trees
at the revisions in [audit.PINS](audit.py). The first four questions come
from issue #31 and serve as development examples. Score the remaining 24
separately. They cover other definitions. Each label gives the relative file,
line and exact name within one project. The path supplies the module or package
scope. A primary target earns grade two and an acceptable alternative grade one.
An empty row calls for abstention. Labels were selected by one coding agent
from source declarations, comments and bodies without inspecting result
ranks. They are judgments, with no independent human validation. Do not
tune on the held-out answers. Missing labels or changed revisions invalidate
a run.

Use the same definitions, optional documentation policy and three-result
limit for every method. Compare ordinary search with one expanded query
that adds only lowercase singular or plural forms of alphabetic words of
at least four letters. Change -ies to -y, -y after a consonant to -ies,
remove a final -s except -ss, otherwise append -s. Keep at most eight new
terms in input order. Skip expansion for exact identifiers found in the
same pool. Never consult the labels for expansion. Record abstentions,
misses, tie handling and regressions on exact questions. Report top-one,
hit at three, average reciprocal rank through three and recall at three
over answerable questions, including alternatives. Also show primary hits,
language counts, paired changes, and answers on empty-label cases. A few
questions cannot establish a language-wide advantage.

Keep ordinary lexical search unless a candidate improves hits by at least
three of the 20 answerable questions, loses no exact first places, does
not lower mean recall and adds no false answers on the four absent cases.
Allow at most 50 ms extra warm p95 per query, 100 MiB additional peak
memory, 100 MiB additional disk including weights, 25% extra cold indexing
time and 250 ms extra one-file refresh time per project. Record cold build,
warm median and p95, index size, peak memory, update cost and the effect
of changing and disabling documentation. Use an approved, already local
model only if available. Report an unavailable comparison as unmeasured.
No downloads, external search or production integration are part of the test.
