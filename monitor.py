"""Show AWS spend for resources tagged project=prostasia over the last 14 days.

  uv run monitor.py
"""

from __future__ import annotations

import datetime as dt

import boto3


def main() -> None:
    ce = boto3.client("ce", region_name="us-east-1")
    end = dt.date.today()
    start = end - dt.timedelta(days=14)
    resp = ce.get_cost_and_usage(
        TimePeriod={"Start": start.isoformat(), "End": end.isoformat()},
        Granularity="DAILY", Metrics=["UnblendedCost"],
        Filter={"Tags": {"Key": "project", "Values": ["prostasia"]}},
        GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
    )
    total = 0.0
    for day in resp["ResultsByTime"]:
        for group in day["Groups"]:
            amount = float(group["Metrics"]["UnblendedCost"]["Amount"])
            if amount > 0.001:
                total += amount
                print(f"{day['TimePeriod']['Start']}  {group['Keys'][0]:40} ${amount:8.3f}")
    print(f"Total tagged spend, last 14 days: ${total:.2f}")
    print("Cost Explorer lags by up to a day. Check the Billing console for anything untagged.")


if __name__ == "__main__":
    main()
