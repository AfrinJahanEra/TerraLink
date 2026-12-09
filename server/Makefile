# Shortcuts for the backend. Run them from the server/ folder.
#   make doctor                       what is ready and what is missing (PHASE=1 asks for more)
#   make models FOLDER=<folder>       copy the model weights from a downloaded models folder (<model>/<file>)
#   make models CHECKOUT=<folder>     or from a checkout of the training code that holds them
#   make test                         run the backend tests
#   make check-migrations             apply the migrations to a throwaway PostGIS database (needs only Docker)
#   make db-up / db-down / db-reset   the local Supabase stack (needs Docker and the Supabase CLI)

PYTHON ?= python3
PHASE ?= 0

.PHONY: doctor models test check-migrations db-up db-down db-reset

doctor:
	$(PYTHON) scripts/doctor.py --phase $(PHASE)

models:
	@test -n "$(FOLDER)$(CHECKOUT)" || { echo "Usage: make models FOLDER=<models folder>  (or CHECKOUT=<training checkout>)"; exit 2; }
	$(PYTHON) ../ml/fetch_models.py $(if $(FOLDER),--from-folder "$(FOLDER)",--from-local "$(CHECKOUT)")

test:
	$(PYTHON) -m pytest -q

check-migrations:
	bash scripts/check_migrations.sh

db-up:
	supabase start

db-down:
	supabase stop

db-reset:
	supabase db reset
