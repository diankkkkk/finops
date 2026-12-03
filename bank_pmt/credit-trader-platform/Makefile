PROFILE ?= fe-vm-rbc
TARGET  ?= dev
APP     := credit-trader

.PHONY: help validate deploy post-deploy seed deploy-all setup teardown build start stop status logs url clean

help:
	@echo "Credit Trader — bundle commands (PROFILE=$(PROFILE), TARGET=$(TARGET))"
	@echo ""
	@echo "  make validate     Validate databricks.yml"
	@echo "  make build        npm run build (frontend → frontend/dist)"
	@echo "  make deploy       bundle deploy (uploads app + registers job)"
	@echo "  make post-deploy  Attach Lakebase + start app + grant SP"
	@echo "  make seed         Run seed_data job in workspace"
	@echo "  make deploy-all   build + deploy + post-deploy + seed"
	@echo ""
	@echo "  make setup        Idempotent from-zero setup (Lakebase + deploy + seed)"
	@echo "  make teardown     Remove everything setup created (app, job, Lakebase)"
	@echo ""
	@echo "  make start        Start the app"
	@echo "  make stop         Stop the app"
	@echo "  make status       App + compute state"
	@echo "  make url          Print app URL"
	@echo "  make logs         Tail app logs in browser"
	@echo "  make clean        Remove .databricks/ sync state"

validate:
	databricks bundle validate -t $(TARGET) -p $(PROFILE)

build:
	cd frontend && npm install && npm run build

deploy:
	databricks bundle deploy -t $(TARGET) -p $(PROFILE)

post-deploy:
	python3 scripts/post_deploy.py --profile $(PROFILE)

seed:
	databricks bundle run seed_data -t $(TARGET) -p $(PROFILE)

deploy-all: build deploy post-deploy seed

setup:
	python3 scripts/setup.py --profile $(PROFILE) --target $(TARGET)

teardown:
	python3 scripts/teardown.py --profile $(PROFILE) --target $(TARGET) --yes

start:
	databricks apps start $(APP) -p $(PROFILE)

stop:
	databricks apps stop $(APP) -p $(PROFILE)

status:
	@databricks apps get $(APP) -p $(PROFILE) -o json | \
		python3 -c "import sys,json; a=json.load(sys.stdin); \
		print(f'app:     {a.get(\"name\")}'); \
		print(f'url:     {a.get(\"url\")}'); \
		print(f'app:     {a.get(\"app_status\",{}).get(\"state\")}'); \
		print(f'compute: {a.get(\"compute_status\",{}).get(\"state\")}'); \
		print(f'sp:      {a.get(\"service_principal_client_id\",\"\")[:12]}...'); \
		print('resources:', [r.get('name') for r in a.get('resources') or []])"

url:
	@databricks apps get $(APP) -p $(PROFILE) -o json | python3 -c "import sys,json; print(json.load(sys.stdin).get('url',''))"

logs:
	@URL=$$(databricks apps get $(APP) -p $(PROFILE) -o json | python3 -c "import sys,json; print(json.load(sys.stdin)['url'])") ; \
	open "$$URL/logz"

clean:
	rm -rf .databricks/
