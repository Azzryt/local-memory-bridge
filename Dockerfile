# Glama / container introspection image.
#
# The supported production platform is Windows with a DPAPI-wrapped key.
# This image runs the MCP stdio server on Linux using the explicit
# LMB_VAULT_KEY opt-in (base64, exactly 32 bytes). Whoever can read the
# container environment can read the vault; treat the key as a secret and
# mount a volume at /data if the vault must survive restarts.
FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .

ENV LMB_VAULT=/data
VOLUME ["/data"]

# LMB_VAULT_KEY must be provided by the deployer; there is no default.
CMD ["sh", "-c", "exec lmb --vault \"$LMB_VAULT\" --project shared serve --client claude"]
