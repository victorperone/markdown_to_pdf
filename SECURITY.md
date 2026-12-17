# Security policy

## Supported versions

Only the latest release receives security fixes.

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub's
[private vulnerability reporting](https://github.com/victorperone/markdown_to_pdf/security/advisories/new)
instead. You should receive an answer within a week.

## Threat model

`markdown-to-pdf` is designed to convert **trusted** documents on your own machine.

- Raw HTML in Markdown is passed to WeasyPrint, which can fetch remote URLs and read local
  files referenced by the document (images, stylesheets, attachments). Do not run the converter
  on untrusted Markdown from a service exposed to other users.
- The quality-assurance commands never print or store document content: they report only
  ratios, counts and truncated SHA-256 hashes, so their output is safe to share in logs.
