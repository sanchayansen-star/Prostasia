# Notebooks

Each day's lab is a Jupyter notebook in `labs/`. Open it in VS Code or Cursor and choose the kernel `.venv (Python 3.12)` (top right, "Select Kernel").

- Run a cell with Shift+Enter. Run them in order; later cells use earlier results.
- If something gets confused, "Restart" the kernel and run from the top.
- The labs import `labs/lablib.py`, a small helper that doesn't depend on the product, so they work on any branch.
- The labs read `LAB_PROVIDER` from `.env`. Change it and restart the kernel to switch provider.
- Cells marked **Build** need the reference build for that day (or your own). On `main` they print what to do instead of failing.
- Cells marked **Exercise** are yours. There's no single right answer.

Please don't commit notebooks with outputs: "Clear All Outputs" before you commit.
