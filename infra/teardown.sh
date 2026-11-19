#!/usr/bin/env bash
# Remove everything FarmPulse created, then prove nothing is left.
#
#   infra/teardown.sh
set -uo pipefail

export AWS_DEFAULT_REGION="${AWS_REGION:-us-east-2}"
STACK=farmpulse
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
CODE_BUCKET="farmpulse-artifacts-$ACCOUNT"
DASH_BUCKET="farmpulse-dashboard-$ACCOUNT"

echo "== 1. Detach, deactivate and delete the simulator certificate(s)"
for CERT_ARN in $(aws iot list-thing-principals --thing-name farmpulse-simulator --query 'principals[]' --output text 2>/dev/null); do
  CERT_ID=${CERT_ARN##*/}
  aws iot detach-thing-principal --thing-name farmpulse-simulator --principal "$CERT_ARN"
  aws iot detach-policy --policy-name farmpulse-sensor-policy --target "$CERT_ARN"
  aws iot update-certificate --certificate-id "$CERT_ID" --new-status INACTIVE
  aws iot delete-certificate --certificate-id "$CERT_ID" && echo "deleted certificate $CERT_ID"
done
rm -f "$ROOT/simulator/certs/"*.pem* "$ROOT/simulator/certs/"*.key "$ROOT/simulator/certs/certificate-arn.txt"

echo "== 2. Empty the dashboard bucket"
aws s3 rm "s3://$DASH_BUCKET" --recursive --quiet 2>/dev/null

echo "== 3. Delete the stack (tables, functions, roles, logs, rule, policy, thing, topic, API, bucket)"
aws cloudformation delete-stack --stack-name "$STACK"
aws cloudformation wait stack-delete-complete --stack-name "$STACK" && echo "stack deleted"

echo "== 4. Delete the code bucket"
aws s3 rm "s3://$CODE_BUCKET" --recursive --quiet 2>/dev/null
aws s3api delete-bucket --bucket "$CODE_BUCKET" 2>/dev/null && echo "code bucket deleted"

echo
echo "== Proof (region $AWS_DEFAULT_REGION). Every list should be empty."
echo "-- stack:";            aws cloudformation describe-stacks --stack-name "$STACK" 2>&1 | tail -1
echo "-- functions:";        aws lambda list-functions --query "Functions[?starts_with(FunctionName,'farmpulse')].FunctionName"
echo "-- tables:";           aws dynamodb list-tables --query "TableNames[?starts_with(@,'farmpulse')]"
echo "-- buckets:";          aws s3api list-buckets --query "Buckets[?starts_with(Name,'farmpulse')].Name"
echo "-- IoT things:";       aws iot list-things --query "things[?starts_with(thingName,'farmpulse')].thingName"
echo "-- IoT rules:";        aws iot list-topic-rules --query "rules[?starts_with(ruleName,'farmpulse')].ruleName"
echo "-- IoT certificates:"; aws iot list-certificates --query "certificates[].certificateId"
echo "-- SNS topics:";       aws sns list-topics --query "Topics[?contains(TopicArn,'farmpulse')].TopicArn"
echo "-- APIs:";             aws apigatewayv2 get-apis --query "Items[?Name=='farmpulse-api'].ApiId"
echo "-- log groups:";       aws logs describe-log-groups --log-group-name-prefix /aws/lambda/farmpulse --query 'logGroups[].logGroupName'
echo "-- IAM roles:";        aws iam list-roles --query "Roles[?starts_with(RoleName,'farmpulse')].RoleName"
echo "checked: $AWS_DEFAULT_REGION"
