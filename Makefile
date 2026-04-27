.PHONY: help annotate sync clean

help:
	@echo ""
	@echo "\033[34mLanelet Annotation Tool\033[0m"
	@echo "======================="
	@echo ""
	@echo "  make annotate   Open the annotator (use File menu to load images)"
	@echo "  make sync       Install/update dependencies"
	@echo "  make clean      Remove .venv and __pycache__"
	@echo ""

# Open the annotator — use File menu to open images/videos
annotate:
	@echo "\033[34mOpening Lanelet Annotator...\033[0m"
	uv run python main.py

sync:
	uv sync

clean:
	rm -rf .venv __pycache__
	@echo "\033[32mCleaned\033[0m"
