#!/usr/bin/env python3
"""
Script to test queries in the Bedrock Knowledge Base for TL-SL3428.

Executes test queries, saves results, and allows quality evaluation.
"""

import boto3
import json
import sys
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
import subprocess

# Configuration
SCRIPT_DIR = Path(__file__).parent
PROJECT_ROOT = SCRIPT_DIR.parent
RESULTS_DIR = PROJECT_ROOT / "test_results"
REGION = "us-east-1"

# Test queries organized by category
TEST_QUERIES = {
    "basic_commands": [
        "What is the syntax of the show command?",
        "How do I configure a FastEthernet interface?",
        "What commands are available in global configuration mode?",
        "How do I access interface configuration mode?",
    ],
    "interface_configuration": [
        "How do I configure the speed and duplex of a FastEthernet interface?",
        "How do I enable or disable a GigabitEthernet interface?",
        "What parameters can I configure in an interface range?",
        "How do I configure the mode of an interface (access or trunk)?",
    ],
    "vlans": [
        "How do I create a new VLAN?",
        "How do I assign an interface to a specific VLAN?",
        "How do I show the configuration of all VLANs?",
        "How do I delete a VLAN?",
    ],
    "qos": [
        "How do I configure QoS on the switch?",
        "What commands are available to configure traffic priorities?",
        "How do I show the QoS configuration?",
    ],
    "monitoring": [
        "How do I show the status of interfaces?",
        "How do I verify the current switch configuration?",
        "What commands show traffic statistics?",
        "How do I show the MAC table of the switch?",
    ],
    "examples": [
        "Give me an example of how to configure interface fastEthernet 1/0/2",
        "Show an example of VLAN 10 configuration",
        "What does a complete example of interface configuration with speed and duplex look like?",
    ],
    "parameters": [
        "What options does the interface command have?",
        "What are the parameters of the show command?",
        "What values can I use to configure the speed of an interface?",
    ],
    "concepts": [
        "What is the difference between access mode and trunk mode on an interface?",
        "How does the QoS priority system work?",
        "What is global configuration mode and what commands does it allow?",
    ],
}


def get_kb_id_from_terraform() -> Optional[str]:
    """Gets the KB ID from Terraform outputs."""
    try:
        terraform_dir = PROJECT_ROOT / "terraform"
        result = subprocess.run(
            ["terraform", "output", "-raw", "knowledge_base_id"],
            cwd=terraform_dir,
            capture_output=True,
            text=True,
            check=True
        )
        return result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        print(f"⚠️  Could not get KB ID from Terraform: {e}")
        return None


def test_query(
    bedrock_client,
    kb_id: str,
    query_text: str,
    category: str,
    num_results: int = 5
) -> Dict:
    """Executes a query and returns the results."""
    print(f"  🔍 Querying: {query_text[:60]}...")
    
    try:
        response = bedrock_client.retrieve(
            knowledgeBaseId=kb_id,
            retrievalQuery={'text': query_text},
            retrievalConfiguration={
                'vectorSearchConfiguration': {
                    'numberOfResults': num_results
                }
            }
        )
        
        retrieval_results = response.get('retrievalResults', [])
        
        # Process results
        results = []
        for i, result in enumerate(retrieval_results, 1):
            score = result.get('score', 0.0)
            location = result.get('location', {}).get('s3Location', {})
            content = result.get('content', {}).get('text', '')
            metadata = result.get('metadata', {})
            
            results.append({
                'rank': i,
                'score': float(score) if score else 0.0,
                'content_preview': content[:200] + "..." if len(content) > 200 else content,
                'content_length': len(content),
                's3_uri': location.get('uri', ''),
                'metadata': metadata
            })
        
        return {
            'query': query_text,
            'category': category,
            'num_results': len(retrieval_results),
            'results': results,
            'success': True,
            'error': None
        }
        
    except Exception as e:
        print(f"    ❌ Error: {e}")
        return {
            'query': query_text,
            'category': category,
            'num_results': 0,
            'results': [],
            'success': False,
            'error': str(e)
        }


def save_results(results: List[Dict], output_file: Path):
    """Saves results to a JSON file."""
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    output_data = {
        'timestamp': datetime.utcnow().isoformat(),
        'total_queries': len(results),
        'successful_queries': sum(1 for r in results if r.get('success', False)),
        'failed_queries': sum(1 for r in results if not r.get('success', False)),
        'queries': results
    }
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)
    
    print(f"\n💾 Results saved to: {output_file}")


def evaluate_result_interactive(result: Dict) -> Dict:
    """Allows interactive evaluation of a result."""
    print(f"\n{'='*80}")
    print(f"Query: {result['query']}")
    print(f"Category: {result['category']}")
    print(f"Results found: {result['num_results']}")
    print(f"{'='*80}")
    
    if not result['success']:
        print(f"❌ This query failed: {result.get('error', 'Unknown error')}")
        return {
            'relevance_score': 0,
            'accuracy_score': 0,
            'completeness_score': 0,
            'notes': 'Query failed'
        }
    
    if result['num_results'] == 0:
        print("⚠️  No results found")
        return {
            'relevance_score': 0,
            'accuracy_score': 0,
            'completeness_score': 0,
            'notes': 'No results found'
        }
    
    # Show top 3 results
    print("\n📄 Top 3 results:")
    for i, res in enumerate(result['results'][:3], 1):
        print(f"\n--- Result {i} (Score: {res['score']:.4f}) ---")
        print(f"Content: {res['content_preview']}")
        print(f"URI: {res['s3_uri']}")
    
    # Interactive evaluation
    print("\n📊 Evaluation (1-5, where 5 is excellent):")
    
    try:
        relevance = input("  Relevance (Are the results relevant?): ").strip()
        relevance_score = int(relevance) if relevance.isdigit() and 1 <= int(relevance) <= 5 else 3
        
        accuracy = input("  Accuracy (Is the information correct?): ").strip()
        accuracy_score = int(accuracy) if accuracy.isdigit() and 1 <= int(accuracy) <= 5 else 3
        
        completeness = input("  Completeness (Is the response complete?): ").strip()
        completeness_score = int(completeness) if completeness.isdigit() and 1 <= int(completeness) <= 5 else 3
        
        notes = input("  Notes (optional): ").strip()
        
        return {
            'relevance_score': relevance_score,
            'accuracy_score': accuracy_score,
            'completeness_score': completeness_score,
            'notes': notes
        }
    except (ValueError, KeyboardInterrupt):
        return {
            'relevance_score': 3,
            'accuracy_score': 3,
            'completeness_score': 3,
            'notes': 'Evaluation skipped'
        }


def evaluate_result_automatic(result: Dict) -> Dict:
    """Automatic evaluation based on metrics."""
    if not result['success']:
        return {
            'relevance_score': 0,
            'accuracy_score': 0,
            'completeness_score': 0,
            'notes': 'Query failed'
        }
    
    if result['num_results'] == 0:
        return {
            'relevance_score': 0,
            'accuracy_score': 0,
            'completeness_score': 0,
            'notes': 'No results found'
        }
    
    # Automatic metrics
    num_results = result['num_results']
    avg_score = sum(r['score'] for r in result['results']) / num_results if num_results > 0 else 0
    avg_content_length = sum(r['content_length'] for r in result['results']) / num_results if num_results > 0 else 0
    
    # Scoring based on metrics
    # Relevance: based on average score (normalized to 0-5)
    relevance_score = min(5, max(1, avg_score * 5))
    
    # Accuracy: we assume that if there are results with good scores, it's probably accurate
    # (this is an approximation, real accuracy requires manual validation)
    accuracy_score = min(5, max(1, avg_score * 4))
    
    # Completeness: based on number of results and content length
    completeness_score = min(5, max(1, (num_results / 5) * 2.5 + (avg_content_length / 500) * 2.5))
    
    return {
        'relevance_score': round(relevance_score, 2),
        'accuracy_score': round(accuracy_score, 2),
        'completeness_score': round(completeness_score, 2),
        'notes': f'Auto: {num_results} results, avg_score={avg_score:.3f}, avg_len={avg_content_length:.0f}'
    }


def generate_report(results: List[Dict], output_file: Path):
    """Generates an evaluation report."""
    report_lines = [
        "# Knowledge Base Evaluation Report",
        f"Date: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}",
        "",
        "## General Summary",
        ""
    ]
    
    total_queries = len(results)
    successful = sum(1 for r in results if r.get('success', False))
    failed = total_queries - successful
    
    report_lines.extend([
        f"- Total queries: {total_queries}",
        f"- Successful queries: {successful} ({successful/total_queries*100:.1f}%)",
        f"- Failed queries: {failed} ({failed/total_queries*100:.1f}%)",
        ""
    ])
    
    # Statistics by category
    report_lines.append("## Statistics by Category")
    report_lines.append("")
    
    categories = {}
    for result in results:
        cat = result.get('category', 'unknown')
        if cat not in categories:
            categories[cat] = {'total': 0, 'success': 0, 'scores': []}
        
        categories[cat]['total'] += 1
        if result.get('success', False):
            categories[cat]['success'] += 1
        
        if 'evaluation' in result:
            eval_data = result['evaluation']
            categories[cat]['scores'].append({
                'relevance': eval_data.get('relevance_score', 0),
                'accuracy': eval_data.get('accuracy_score', 0),
                'completeness': eval_data.get('completeness_score', 0),
            })
    
    for cat, stats in categories.items():
        report_lines.append(f"### {cat}")
        report_lines.append(f"- Queries: {stats['total']}")
        report_lines.append(f"- Successful: {stats['success']} ({stats['success']/stats['total']*100:.1f}%)")
        
        if stats['scores']:
            avg_relevance = sum(s['relevance'] for s in stats['scores']) / len(stats['scores'])
            avg_accuracy = sum(s['accuracy'] for s in stats['scores']) / len(stats['scores'])
            avg_completeness = sum(s['completeness'] for s in stats['scores']) / len(stats['scores'])
            
            report_lines.append(f"- Average relevance: {avg_relevance:.2f}/5")
            report_lines.append(f"- Average accuracy: {avg_accuracy:.2f}/5")
            report_lines.append(f"- Average completeness: {avg_completeness:.2f}/5")
        
        report_lines.append("")
    
    # Problematic queries
    report_lines.append("## Problematic Queries")
    report_lines.append("")
    
    problematic = [r for r in results if not r.get('success', False) or r.get('num_results', 0) == 0]
    if problematic:
        for result in problematic:
            report_lines.append(f"- **{result['query']}**")
            if not result.get('success', False):
                report_lines.append(f"  - Error: {result.get('error', 'Unknown')}")
            else:
                report_lines.append(f"  - No results")
            report_lines.append("")
    else:
        report_lines.append("No problematic queries.")
        report_lines.append("")
    
    # Save report
    report_file = output_file.parent / f"{output_file.stem}_report.md"
    with open(report_file, 'w', encoding='utf-8') as f:
        f.write('\n'.join(report_lines))
    
    print(f"📊 Report generated at: {report_file}")


def main():
    """Main function."""
    print("🚀 Starting Knowledge Base tests")
    print("=" * 80)
    
    # Get KB ID
    kb_id = get_kb_id_from_terraform()
    if not kb_id:
        kb_id = input("Enter Knowledge Base ID manually: ").strip()
        if not kb_id:
            print("❌ KB ID required. Exiting.")
            sys.exit(1)
    
    print(f"✅ KB ID: {kb_id}")
    
    # Create Bedrock client
    try:
        bedrock_client = boto3.client('bedrock-agent-runtime', region_name=REGION)
        print(f"✅ Bedrock client initialized (region: {REGION})")
    except Exception as e:
        print(f"❌ Error creating Bedrock client: {e}")
        sys.exit(1)
    
    # Prepare queries
    all_queries = []
    for category, queries in TEST_QUERIES.items():
        for query in queries:
            all_queries.append((query, category))
    
    print(f"\n📋 Total queries to execute: {len(all_queries)}")
    print(f"   Categories: {len(TEST_QUERIES)}")
    
    # Ask for evaluation mode
    print("\n🔧 Evaluation mode:")
    print("  1. Interactive (manual step-by-step evaluation)")
    print("  2. Automatic (automatic metrics)")
    eval_mode = input("Select mode (1/2, default=2): ").strip() or "2"
    
    interactive = eval_mode == "1"
    
    # Execute queries
    print(f"\n{'='*80}")
    print("Executing queries...")
    print(f"{'='*80}\n")
    
    results = []
    for i, (query, category) in enumerate(all_queries, 1):
        print(f"\n[{i}/{len(all_queries)}] Category: {category}")
        result = test_query(bedrock_client, kb_id, query, category)
        results.append(result)
        
        # Evaluate result
        if interactive:
            evaluation = evaluate_result_interactive(result)
        else:
            evaluation = evaluate_result_automatic(result)
            print(f"  ✅ Automatic evaluation: R={evaluation['relevance_score']:.2f}, "
                  f"A={evaluation['accuracy_score']:.2f}, C={evaluation['completeness_score']:.2f}")
        
        result['evaluation'] = evaluation
    
    # Save results
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    output_file = RESULTS_DIR / f"kb_test_results_{timestamp}.json"
    save_results(results, output_file)
    
    # Generate report
    generate_report(results, output_file)
    
    # Final summary
    print(f"\n{'='*80}")
    print("✅ Tests completed")
    print(f"{'='*80}")
    print(f"Total queries: {len(results)}")
    print(f"Successful: {sum(1 for r in results if r.get('success', False))}")
    print(f"Failed: {sum(1 for r in results if not r.get('success', False))}")
    print(f"\nResults saved to: {output_file}")
    print(f"Report generated at: {output_file.parent / f'{output_file.stem}_report.md'}")


if __name__ == "__main__":
    main()
