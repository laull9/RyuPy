import sys
import harbor
print(harbor.Direct().run([-3,4,1]),harbor.count([1,-2,5]),harbor.unit,harbor.scale)
print(harbor.Direct is harbor.Report, harbor.bundle is sys.modules['harbor.bundle'], harbor.bundle.line.Report is harbor.Report)
harbor.config.values.weight=7
print(harbor.Report().run([2,3]),harbor.config.values.weight)
