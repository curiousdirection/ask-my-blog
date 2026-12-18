# PyYAML

Version: 6.0.5

- Use `yaml.safe_load` for front matter. It builds only plain Python objects, so a file cannot run code. ([PyYAML documentation](https://pyyaml.org/wiki/PyYAMLDocumentation))
- YAML timestamps load as `datetime.datetime` and plain dates as `datetime.date`. The blog uses both forms. ([YAML 1.1 timestamp type](https://yaml.org/type/timestamp.html))
