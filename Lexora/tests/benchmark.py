import argparse
import json
import time
import urllib.request
from uuid import uuid4


def fake(i):
    letters = []
    for _ in range(5):
        letters.append(chr(97+i%26))
        i//=26
    return "scale"+ "".join(reversed(letters))


def measure(url,endpoint,data=None):
    t=time.perf_counter()
    request=urllib.request.Request(url+"/api"+endpoint,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type":"application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request,timeout=90) as response:
        result=json.load(response)
    elapsed=time.perf_counter()-t
    print(f"{endpoint[:58]:58} {elapsed*1000:8.0f} ms")
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--url",required=True)
    parser.add_argument("--expect-data",required=True)
    args=parser.parse_args()
    url=args.url
    if measure(url,"/health")["data"]!=args.expect_data or measure(url,"/words?limit=1")["total"]:
        raise SystemExit("需要空白并明确指定的独立测试数据库")
    rows=[{"word":fake(i),"fields":{"definitions":[{"zh":"仅供性能测试"}]}} for i in range(50000)]
    result=measure(url,"/import",{"rows":rows,"token":uuid4().hex})
    assert result["new"]==50000
    assert measure(url,"/words?limit=100")["total"]==50000
    assert len(measure(url,"/words?offset=49800&limit=100")["words"])==100
    assert measure(url,"/words?q="+fake(49999))["total"]==1
    assert measure(url,"/study")["total"]==50
    assert measure(url,"/stats")["total"]==50000


if __name__=="__main__":
    main()

