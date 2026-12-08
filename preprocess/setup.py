{
  "name": "circuit-analysis-project",
  "version": "0.1.0",
  "description": "A project for analyzing circuit paths and identifying symmetry in transistor networks.",
  "author": "Your Name",
  "author_email": "your.email@example.com",
  "license": "MIT",
  "packages": [
    "src"
  ],
  "install_requires": [
    "pandas",
    "networkx"
  ],
  "python_requires": ">=3.6",
  "entry_points": {
    "console_scripts": [
      "circuit-analyze=src.main:main"
    ]
  }
}