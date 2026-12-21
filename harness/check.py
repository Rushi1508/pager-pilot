import run
print("targets up:", run.prom('count(up{namespace="shop"})'))
print("err:", run.prom(run.ERR_Q), "p95:", run.prom(run.P95_Q))
print("health:", run.health())
