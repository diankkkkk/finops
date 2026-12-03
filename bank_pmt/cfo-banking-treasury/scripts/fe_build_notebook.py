# Databricks notebook source
# Build the cfo-treasury React frontend on serverless compute (this VM has no npm egress).
# Input:  /Volumes/treasury_catalog/treasury_cc/build_artifacts/frontend_src.tar.gz
# Output: /Volumes/treasury_catalog/treasury_cc/build_artifacts/frontend_dist.tar.gz
import subprocess, os, platform

WORK = "/tmp/febuild"
VOL = "/Volumes/bank_pmt/cfo_banking_treasury/build_artifacts"
NODE_VER = "v20.19.0"

def sh(cmd):
    print("+", cmd[:200])
    p = subprocess.run(["bash", "-c", cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    print(p.stdout[-12000:])
    if p.returncode != 0:
        raise RuntimeError("command failed (%s)" % p.returncode)

sh("rm -rf %s && mkdir -p %s" % (WORK, WORK))
sh("cp %s/frontend_src.tar.gz %s/ && cd %s && tar xzf frontend_src.tar.gz && ls frontend | head" % (VOL, WORK, WORK))

arch = "arm64" if platform.machine() in ("aarch64", "arm64") else "x64"
node_dir = "node-%s-linux-%s" % (NODE_VER, arch)
sh("cd {w} && curl -fsSL https://nodejs.org/dist/{v}/{d}.tar.gz -o node.tgz && tar xzf node.tgz".format(w=WORK, v=NODE_VER, d=node_dir))
PATH = "%s/%s/bin:%s" % (WORK, node_dir, os.environ["PATH"])

sh('export PATH="%s" && node --version && npm --version' % PATH)
sh('export PATH="{p}" && cd {w}/frontend && npm ci --no-audit --no-fund 2>&1 | tail -5 && npm run build'.format(p=PATH, w=WORK))
sh("cd %s/frontend && ls -la dist dist/assets && tar czf %s/frontend_dist.tar.gz -C dist ." % (WORK, WORK))
sh("cp %s/frontend_dist.tar.gz %s/ && ls -la %s/" % (WORK, VOL, VOL))
print("BUILD_AND_UPLOAD_OK")
