# Contributing

Thanks for helping make agents safer to run.

## The one rule
Every change to the guard lands with rows in the probe table (`hooks/test_guard.py`): one that shows the bug, and
the everyday commands around it that must still be allowed. Then run:

```bash
cp -R . ~/Manas            # the guard protects ~/Manas by name, so tests run from there
/usr/bin/python3 -ISB ~/Manas/hooks/test_guard.py
/usr/bin/python3 -ISB ~/Manas/engine/test_spend.py
```

Both must end in `ALL PASS`.

## Style
- Python 3.9+, standard library only. No new dependencies.
- Rules read the command; they never run it.
- A refusal is one line that says what was refused and why.
