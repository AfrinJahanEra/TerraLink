# Shortcuts for the backend. Run them from the server/ folder.
#   make doctor                       what is ready and what is missing (PHASE=1 asks for more)
#   make models FOLDER=<folder>       copy the model weights from a downloaded models folder (<model>/<file>)
#   make models CHECKOUT=<folder>     or from a checkout of the training code that holds them
#   make test                         run the backend tests
#   make check-migrations             apply the migrations to a throwaway PostGIS database (needs only Docker)
#   make smoke                        build the Docker image and prove the API and worker run (needs only Docker)
#   make test-db                      run the tests that need a real database, against a throwaway one
#   make db-up / db-down / db-reset   the local Supabase stack (needs Docker and the Supabase CLI)

PYTHON ?= python3
PHASE ?= 0

.PHONY: doctor models test smoke test-db check-migrations db-up db-down db-reset

doctor:
	$(PYTHON) scripts/doctor.py --phase $(PHASE)

models:
	@test -n "$(FOLDER)$(CHECKOUT)" || { echo "Usage: make models FOLDER=<models folder>  (or CHECKOUT=<training checkout>)"; exit 2; }
	$(PYTHON) ../ml/fetch_models.py $(if $(FOLDER),--from-folder "$(FOLDER)",--from-local "$(CHECKOUT)")

test:
	$(PYTHON) -m pytest -q

smoke:
	bash scripts/with_test_db.sh bash scripts/smoke_container.sh

test-db:
	bash scripts/with_test_db.sh $(PYTHON) -m pytest -q tests/db

check-migrations:
	bash scripts/with_test_db.sh

db-up:
	supabase start

db-down:
	supabase stop

db-reset:
	supabase db reset
