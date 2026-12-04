#!/usr/bin/env bash
# Deploy FarmPulse to AWS: package the Lambdas, deploy the CloudFormation stack,
# upload the dashboard, and give the simulator its IoT certificate.
#
#   ALERT_EMAIL=you@example.com infra/deploy.sh
#
# Safe to run again: it updates the stack and keeps an existing certificate.
set -euo pipefail

export AWS_DEFAULT_REGION="${AWS_REGION:-us-east-2}"
STACK=farmpulse
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
CODE_BUCKET="farmpulse-artifacts-$ACCOUNT"
CERTS="$ROOT/simulator/certs"
TAGS="Course=CS446 Project=FarmPulse Owner=Chaaban-Villalobos-Zapata Team=Group10"
: "${ALERT_EMAIL:?Set ALERT_EMAIL to the address that should get alerts}"

echo "== 1. Code bucket"
aws s3api head-bucket --bucket "$CODE_BUCKET" 2>/dev/null || {
  aws s3api create-bucket --bucket "$CODE_BUCKET" \
    --create-bucket-configuration LocationConstraint="$AWS_DEFAULT_REGION" >/dev/null
  aws s3api put-bucket-tagging --bucket "$CODE_BUCKET" \
    --tagging 'TagSet=[{Key=Course,Value=CS446},{Key=Project,Value=FarmPulse}]'
}

echo "== 2. Package the Lambdas"
BUILD="$ROOT/.build"; rm -rf "$BUILD"; mkdir -p "$BUILD"
for fn in ingest query; do
  (cd "$ROOT/lambdas/$fn" && zip -qj "$BUILD/$fn.zip" app.py)
  HASH=$(shasum "$BUILD/$fn.zip" | cut -c1-12)
  aws s3 cp --quiet "$BUILD/$fn.zip" "s3://$CODE_BUCKET/$fn-$HASH.zip"
  if [ "$fn" = ingest ]; then INGEST_KEY="$fn-$HASH.zip"; else QUERY_KEY="$fn-$HASH.zip"; fi
done

echo "== 3. Deploy the CloudFormation stack (a few minutes the first time)"
aws cloudformation deploy --stack-name "$STACK" \
  --template-file "$ROOT/infra/template.yaml" \
  --capabilities CAPABILITY_NAMED_IAM --no-fail-on-empty-changeset \
  --tags $TAGS \
  --parameter-overrides AlertEmail="$ALERT_EMAIL" CodeBucket="$CODE_BUCKET" \
    IngestCodeKey="$INGEST_KEY" QueryCodeKey="$QUERY_KEY" TempMin=59 TempMax=90

output() { aws cloudformation describe-stacks --stack-name "$STACK" \
  --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
API_URL=$(output ApiUrl); DASH_BUCKET=$(output DashboardBucketName); DASH_URL=$(output DashboardUrl)

echo "== 4. Upload the dashboard"
echo "const API_URL = \"$API_URL\";" > "$BUILD/config.js"
aws s3 cp --quiet "$ROOT/dashboard/index.html" "s3://$DASH_BUCKET/index.html" --content-type text/html
aws s3 cp --quiet "$ROOT/dashboard/app.js" "s3://$DASH_BUCKET/app.js" --content-type application/javascript
aws s3 cp --quiet "$BUILD/config.js" "s3://$DASH_BUCKET/config.js" --content-type application/javascript --cache-control no-cache

echo "== 5. Simulator certificate"
mkdir -p "$CERTS"
aws iot describe-endpoint --endpoint-type iot:Data-ATS --query endpointAddress --output text > "$CERTS/endpoint.txt"
if [ ! -s "$CERTS/certificate-arn.txt" ]; then
  aws iot create-keys-and-certificate --set-as-active \
    --certificate-pem-outfile "$CERTS/device.pem.crt" \
    --private-key-outfile "$CERTS/private.pem.key" \
    --query certificateArn --output text > "$CERTS/certificate-arn.txt"
  chmod 600 "$CERTS/private.pem.key"
  CERT_ARN=$(cat "$CERTS/certificate-arn.txt")
  aws iot attach-policy --policy-name farmpulse-sensor-policy --target "$CERT_ARN"
  aws iot attach-thing-principal --thing-name farmpulse-simulator --principal "$CERT_ARN"
fi
[ -s "$CERTS/AmazonRootCA1.pem" ] || curl -sS -o "$CERTS/AmazonRootCA1.pem" https://www.amazontrust.com/repository/AmazonRootCA1.pem

echo
echo "Done."
echo "  Dashboard: $DASH_URL"
echo "  API:       $API_URL/readings"
echo "  Alerts go to $ALERT_EMAIL (click the AWS confirmation email once)."
