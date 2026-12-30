# RoadGuard AI - one-command reproduction.
#   make all      data -> network -> world -> models -> evaluation -> vision -> CAPMAS check -> tests
#   make app      run the web app on http://127.0.0.1:5000
# Everything is seeded; the numbers in README.md come out of `make all`.

PY ?= python3
SEED ?= 20261230

.PHONY: all setup data network world eval vision vision_real coverage capmas ablations test report app clean

all: data network world eval vision capmas test
	@echo "reports: reports/eval_report.md reports/vision_report.md reports/capmas_check.json"

setup:
	$(PY) -m pip install -r requirements.txt

data:
	$(PY) scripts/fetch_data.py

network: data/osm_egypt.json
	$(PY) scripts/build_network_national.py

world: data/network_national.json
	$(PY) scripts/build_world.py $(SEED)

eval: data/network_national.json
	$(PY) scripts/run_eval.py

vision: data/network_national.json
	$(PY) scripts/run_vision_eval.py

# real-frame pavement/lighting models; needs data/mapillary/frames/ (gitignored, ~40 GB mirror)
vision_real:
	$(PY) scripts/train_real_vision_full.py

# every segment with Mapillary imagery -> real observation; needs the tiles fetched first
coverage:
	$(PY) scripts/mapillary_coverage.py --purge

capmas: data/egy_adm1.geojson
	$(PY) scripts/capmas_check.py

test:
	$(PY) -m unittest discover -s tests -q

ablations:
	$(PY) scripts/ablations.py
	$(PY) scripts/experiment_boosting.py

report:
	cd reports && pandoc technical_report.md -f markdown -t html5 -s -c technical_report.css -o _tr.html \
	  && wkhtmltopdf --enable-local-file-access -q --page-size A4 --margin-top 16mm --margin-bottom 14mm \
	     --margin-left 15mm --margin-right 15mm _tr.html RoadGuard_AI_technical_report.pdf \
	  && rm -f _tr.html

app:
	cd webapp && $(PY) app.py

clean:
	rm -f data/osm_egypt.json data/world.json data/trained.json
