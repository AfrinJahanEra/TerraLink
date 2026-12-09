# Shortcuts for the backend. Run them from the server/ folder.
#   make doctor                       what is ready and what is missing (PHASE=1 asks for more)
#   make models CHECKOUT=<folder>     copy the model weights from the checkout that holds them
#   make test                         run the backend tests
#   make check-migrations             apply the migrations to a throwaway PostGIS database (needs only Docker)
#   make db-up / db-down / db-reset   the local Supabase stack (needs Docker and the Supabase CLI)

PYTHON ?= python3
PHASE ?= 0

.PHONY: doctor models test check-migrations db-up db-down db-reset

doctor:
	$(PYTHON) scripts/doctor.py --phase $(PHASE)

models:
	@test -n "$(CHECKOUT)" || { echo "Usage: make models CHECKOUT=<checkout that holds the weights>"; exit 2; }
	$(PYTHON) ../ml/fetch_models.py --from-local "$(CHECKOUT)"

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
