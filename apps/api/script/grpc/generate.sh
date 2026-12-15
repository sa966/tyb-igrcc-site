#!/bin/bash
# Script to generate Python, TypeScript, and Dart gRPC code from protobuf definitions

set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PROTO_DIR="$PROJECT_ROOT/proto"
PYTHON_OUTPUT_DIR="$PROJECT_ROOT/src/grpc"
TS_OUTPUT_DIR="$PROJECT_ROOT/client/typescript"
DART_OUTPUT_DIR="$PROJECT_ROOT/client/dart"

echo
echo "📁 Proto directory: $PROTO_DIR"
echo "📁 Python output directory: $PYTHON_OUTPUT_DIR"
echo "📁 TypeScript output directory: $TS_OUTPUT_DIR"
echo "📁 Dart output directory: $DART_OUTPUT_DIR"
echo

mkdir -p "$PYTHON_OUTPUT_DIR"
mkdir -p "$TS_OUTPUT_DIR"
mkdir -p "$DART_OUTPUT_DIR"

# Find all .proto files
PROTO_FILES=($(find "$PROTO_DIR" -name "*.proto" -type f))

if [ ${#PROTO_FILES[@]} -eq 0 ]; then
    echo "❌ No .proto files found in $PROTO_DIR"
    exit 1
fi

# Generate services.proto first (it imports others)
SERVICES_FILE="$PROTO_DIR/services.proto"
if [ -f "$SERVICES_FILE" ]; then
    SERVICES_FILES=("$SERVICES_FILE")
    OTHER_FILES=($(find "$PROTO_DIR" -name "*.proto" -not -name "services.proto" -type f))
    PROTO_FILES=("${SERVICES_FILES[@]}" "${OTHER_FILES[@]}")
fi

echo "🚀 Generating Python gRPC code..."
poetry run python -m grpc_tools.protoc \
    --proto_path="$PROTO_DIR" \
    --python_out="$PYTHON_OUTPUT_DIR" \
    --grpc_python_out="$PYTHON_OUTPUT_DIR" \
    "${PROTO_FILES[@]}"

if [ $? -eq 0 ]; then
    echo "✅ Python gRPC code generation successful!"
    echo "📝 Creating __init__.py files..."
    find "$PYTHON_OUTPUT_DIR" -type d -exec touch {}/__init__.py \;
else
    echo "❌ Error generating Python gRPC code"
    exit 1
fi

echo "🚀 Generating TypeScript gRPC code..."
echo "📦 Installing TypeScript protobuf tools locally..."
cd "$(dirname "$TS_OUTPUT_DIR")"
if [ ! -d "node_modules" ]; then
    npm install ts-proto ts-morph
else
    # Install missing packages if they don't exist
    npm install ts-proto ts-morph
fi
cd "$PROJECT_ROOT"

echo "🔧 Generating TypeScript definitions..."
npx protoc \
    --proto_path="$PROTO_DIR" \
    --plugin=./client/node_modules/.bin/protoc-gen-ts_proto \
    --ts_proto_out="$TS_OUTPUT_DIR" \
    --ts_proto_opt=esModuleInterop=true,forceLong=long,useOptionals=messages,outputClientImpl=grpc-js \
    "${PROTO_FILES[@]}"

if [ $? -eq 0 ]; then
    echo "✅ TypeScript gRPC code generation successful!"
    echo "📝 Generating index.ts file..."
    cd "$(dirname "$TS_OUTPUT_DIR")"
    node script/gen-index.mjs
    cd "$PROJECT_ROOT"
    echo "✅ Index file generation successful!"
else
    echo "❌ Error generating TypeScript gRPC code"
    exit 1
fi

echo "🚀 Generating Dart gRPC code..."
echo "📦 Installing Dart protobuf tools locally..."
cd "$(dirname "$DART_OUTPUT_DIR")"
if [ ! -f "pubspec.lock" ]; then
    dart pub get
else
    # Install missing packages if they don't exist
    dart pub get
fi

# Activate protoc plugin locally
dart pub global activate protoc_plugin
export PATH="$PATH:$HOME/.pub-cache/bin"
cd "$PROJECT_ROOT"

echo "🔧 Generating Dart definitions..."
protoc \
    --proto_path="$PROTO_DIR" \
    --dart_out=grpc:"$DART_OUTPUT_DIR" \
    "${PROTO_FILES[@]}"

if [ $? -eq 0 ]; then
    echo "✅ Dart gRPC code generation successful!"
else
    echo "❌ Error generating Dart gRPC code"
    exit 1
fi

echo "🎉 All gRPC code generation completed successfully!"
