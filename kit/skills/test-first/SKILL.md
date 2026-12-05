---
name: test-first
description: Use when adding behaviour or fixing a bug in code that has tests: write the failing test first, make it pass with the least code, then tidy while green.
---

Red, green, tidy. The test comes first so it proves something: a test written after the code tends to test what the code does, not what it should do.

**Red.**
- Write one test for one behaviour, named as a sentence: "rejects a stage payment short of the agreed total without a reason".
- Run it and watch it fail, for the right reason. A test that fails on an import error or a typo has proven nothing. A test that passes before the change is testing the wrong thing; fix the test.
- For a bug, the first test is the repro. It must fail on today's code.

**Green.**
- Write the least code that makes it pass. No extra branches for cases no test asks for yet.
- Run the single test, then the whole suite for that area. Read the output.

**Tidy.**
- With everything green, remove duplication and unclear names. Run the tests again after each tidy step. Behaviour does not change in this phase.

What to test:
- Real behaviour through the real interface: the function's inputs and outputs, the route's response, the record that ends up in the database. Use the real database or a real local instance where the project allows it.
- Mock only what you do not own and cannot run locally (an outside API, a mail server, WhatsApp). Never mock the unit under test, and never assert that a mock was called as a stand-in for checking the result.
- Edges that bite in this estate: local time day boundaries, currency rounding, empty and duplicate rows, two requests at once, a missing optional field, Node 18 quirks.
- One assertion idea per test. When it fails, its name should say what broke.

Use the project's real suite; if it will not start, fix the harness first or say so, rather than skipping tests silently.

When test-first does not fit (pure layout, a one-line config, an exploratory spike), say so in one line and name the check that replaces the test: a browser action, a command and its expected output. Spikes get thrown away, not promoted.

Done means: the new test failed before, passes now, the area's suite is green, and the output was read, not assumed.
