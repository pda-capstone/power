# logger.py
# last updated: 7/16/2026
# Author: Nelson Nguyen

import csv


class Logger:
    def __init__(self):
        self.file = None
        self.writer = None

    def start_logging(self, filename, governor, workload):

        self.file = open(filename, "w", newline="")

        self.writer = csv.DictWriter(
            self.file,
            fieldnames=[
                "timestamp",
                governor,
                workload,
                "voltage",
                "current",
                "power",
            ],
        )

        self.writer.writeheader()

    def log_measurement(self, measurement):
        self.writer.writerow(measurement)

    def stop_logging(self):
        if self.file:
            self.file.close()
            self.file = None
            self.writer = None
