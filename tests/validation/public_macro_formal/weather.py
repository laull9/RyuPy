"""28-day qualified US station-day temperature data report in integer tenths Celsius."""
import sys

class StationTotals:
    def __init__(self, minimum, maximum):
        self.count = 0
        self.low = minimum
        self.high = maximum
        self.sum_low = 0
        self.sum_high = 0
        self.max_range = 0

    def record(self, minimum, maximum):
        self.count += 1
        self.sum_low += minimum
        self.sum_high += maximum
        if minimum < self.low:
            self.low = minimum
        if maximum > self.high:
            self.high = maximum
        day_range = maximum - minimum
        if day_range > self.max_range:
            self.max_range = day_range

def report(period):
    days = {}
    with open("weather-" + str(period) + ".tsv", "r", encoding="ascii") as f:
        for line in f:
            row = line.split("\t")
            station = int(row[0])
            date = int(row[1])
            element = int(row[2])
            temperature = int(row[3])
            key = (station, date)
            pair = days.get(key)
            if pair is None:
                pair = [None, None]
                days[key] = pair
            pair[element] = temperature
    summaries = {}
    complete = 0
    incomplete = 0
    crossed = 0
    for key in days:
        pair = days[key]
        minimum, maximum = pair
        if minimum is None or maximum is None:
            incomplete += 1
            continue
        complete += 1
        # Crossed temperature extrema are not physical ranges; report, do not silently use in statistics.
        if maximum < minimum:
            crossed += 1
            continue
        station = key[0]
        item = summaries.get(station)
        if item is None:
            item = StationTotals(minimum, maximum)
            summaries[station] = item
        item.record(minimum, maximum)

    print("weather", period, len(days), complete, incomplete, crossed, len(summaries))
    for station in sorted(summaries):
        item = summaries[station]
        print(station, item.count, item.low, item.high, item.sum_low, item.sum_high, item.max_range)

for period in range(int(sys.argv[1])):
    report(period)
