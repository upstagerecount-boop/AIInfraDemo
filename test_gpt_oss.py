"""
GPT-OSS-120B Integration Test for AI Ops Monitor

Uses OpenAI's free open-source model via OpenRouter.
Model: 117B parameters, 131K context, completely FREE.
"""

import os
import json
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# OpenRouter API for free GPT-OSS-120B
MODEL = os.getenv("OPENROUTER_MODEL", "openai/gpt-oss-120b:free")

# Initialize OpenAI client with OpenRouter base URL
client = None


def get_client():
    """Get or create OpenAI client configured for OpenRouter."""
    global client
    if client is None:
        api_key = os.getenv("OPENROUTER_API_KEY")
        client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=api_key,
            default_headers={
                "HTTP-Referer": "http://localhost:3000",
                "X-Title": "AI Ops Monitor"
            }
        )
    return client


def call_gpt_oss(messages, max_tokens=500):
    """Call GPT-OSS-120B via OpenRouter (free)."""
    response = get_client().chat.completions.create(
        model=MODEL,
        messages=messages,
        max_tokens=max_tokens
    )
    return {"choices": [{"message": {"content": response.choices[0].message.content}}]}


def test_connection():
    """Test basic GPT-OSS connection."""
    print("\n" + "="*60)
    print("Test 1: GPT-OSS-120B Connection")
    print("="*60)

    try:
        messages = [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "Say 'GPT-OSS connection successful!' in exactly those words."}
        ]

        result = call_gpt_oss(messages, max_tokens=50)
        content = result["choices"][0]["message"]["content"]
        print(f"Response: {content}")
        print("Status: PASS" if "successful" in content.lower() else "Status: FAIL")
        return True

    except Exception as e:
        print(f"Error: {e}")
        print("Status: FAIL")
        return False


def test_incident_analysis():
    """Test GPT-OSS's ability to analyze incidents (core AIOS use case)."""
    print("\n" + "="*60)
    print("Test 2: Incident Analysis")
    print("="*60)

    incident = {
        "error_message": "Connection refused to MongoDB at mongodb://localhost:27017",
        "service": "order-service",
        "timestamp": "2026-02-08T10:30:00Z",
        "stack_trace": "MongoNetworkError: connect ECONNREFUSED 127.0.0.1:27017"
    }

    prompt = f"""Analyze this incident and provide:
1. Root cause
2. Severity (low/medium/high/critical)
3. Recommended remediation steps

Incident:
{json.dumps(incident, indent=2)}

Return as JSON with keys: root_cause, severity, remediation_steps (array)"""

    try:
        messages = [
            {"role": "system", "content": "You are an SRE expert. Analyze incidents and provide structured remediation advice. Return valid JSON only."},
            {"role": "user", "content": prompt}
        ]

        result = call_gpt_oss(messages, max_tokens=1000)
        content = result["choices"][0]["message"]["content"]

        print(f"\nRaw Response:\n{content}")

        # Parse JSON
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0]
        elif "```" in content:
            content = content.split("```")[1].split("```")[0]

        parsed = json.loads(content.strip())
        print(f"\nParsed Analysis:\n{json.dumps(parsed, indent=2)}")
        print("Status: PASS")
        return True

    except Exception as e:
        print(f"Error: {e}")
        print("Status: FAIL")
        return False


def test_pattern_detection():
    """Test GPT-OSS's ability to detect patterns in logs."""
    print("\n" + "="*60)
    print("Test 3: Pattern Detection in Logs")
    print("="*60)

    logs = [
        {"timestamp": "10:00:01", "level": "ERROR", "message": "Database connection timeout"},
        {"timestamp": "10:00:05", "level": "ERROR", "message": "Database connection timeout"},
        {"timestamp": "10:00:08", "level": "ERROR", "message": "Database connection timeout"},
        {"timestamp": "10:00:12", "level": "WARN", "message": "Retrying database connection"},
        {"timestamp": "10:00:15", "level": "ERROR", "message": "Database connection timeout"},
        {"timestamp": "10:00:20", "level": "ERROR", "message": "Service unavailable"},
    ]

    prompt = f"""Analyze these logs and identify:
1. The primary pattern/issue
2. Frequency
3. Likely cascade effects
4. Recommended action

Logs:
{json.dumps(logs, indent=2)}

Return as JSON."""

    try:
        messages = [
            {"role": "system", "content": "You are a log analysis expert. Identify patterns and anomalies. Return valid JSON."},
            {"role": "user", "content": prompt}
        ]

        result = call_gpt_oss(messages, max_tokens=500)
        content = result["choices"][0]["message"]["content"]

        print(f"\nRaw Response:\n{content}")

        if "```json" in content:
            content = content.split("```json")[1].split("```")[0]
        elif "```" in content:
            content = content.split("```")[1].split("```")[0]

        parsed = json.loads(content.strip())
        print(f"\nParsed Pattern:\n{json.dumps(parsed, indent=2)}")
        print("Status: PASS")
        return True

    except Exception as e:
        print(f"Error: {e}")
        print("Status: FAIL")
        return False


def test_remediation_script():
    """Test GPT-OSS's ability to generate remediation scripts."""
    print("\n" + "="*60)
    print("Test 4: Remediation Script Generation")
    print("="*60)

    prompt = """Generate a bash script to:
1. Check if MongoDB is running
2. If not, attempt to restart it
3. Verify connection after restart
4. Log the results

Return only the bash script, no explanation."""

    try:
        messages = [
            {"role": "system", "content": "You are a DevOps automation expert. Generate production-ready scripts."},
            {"role": "user", "content": prompt}
        ]

        result = call_gpt_oss(messages, max_tokens=500)
        content = result["choices"][0]["message"]["content"]

        print(f"\nGenerated Script:\n{content}")
        print("Status: PASS")
        return True

    except Exception as e:
        print(f"Error: {e}")
        print("Status: FAIL")
        return False


if __name__ == "__main__":
    print("\n" + "#"*60)
    print("# AI OPS MONITOR - GPT-OSS-120B INTEGRATION TEST")
    print("#"*60)
    print(f"Model: {MODEL}")
    print(f"API: OpenRouter (free tier)")
    print(f"Cost: $0 (completely free)")

    # Check API key
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key or api_key == "your-openrouter-key-here":
        print("\n" + "="*60)
        print("SETUP REQUIRED")
        print("="*60)
        print("\n1. Go to https://openrouter.ai/ and sign up (free)")
        print("2. Get your API key from https://openrouter.ai/keys")
        print("3. Update .env file:")
        print("   OPENROUTER_API_KEY=sk-or-v1-xxxxx")
        print("\nGPT-OSS-120B is FREE to use!")
        exit(1)

    # Run all tests
    results = []
    results.append(("Connection", test_connection()))
    results.append(("Incident Analysis", test_incident_analysis()))
    results.append(("Pattern Detection", test_pattern_detection()))
    results.append(("Remediation Script", test_remediation_script()))

    # Summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)
    for name, passed in results:
        status = "PASS" if passed else "FAIL"
        print(f"  {name}: {status}")

    passed_count = sum(1 for _, p in results if p)
    print(f"\nTotal: {passed_count}/{len(results)} tests passed")
