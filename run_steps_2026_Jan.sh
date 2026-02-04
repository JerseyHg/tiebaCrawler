$kw = "gay"
$pages = 125
$limitThreads = 10000
$capPages = 50

$run = "data\runs\$(Get-Date -Format yyyyMMdd_HHmm)_${kw}_p${pages}_t${limitThreads}"

mkdir "$run\plans","$run\html\forum","$run\html\thread","$run\jsonl","$run\logs" -Force | Out-Null

python .\step0a_generate_forum_plan.py --kw $kw --pages $pages --out "$run\plans\forum_plan_test_2.csv" --outdir "$run\html\forum"
python .\step4d_playwright_save_html.py --plan "$run\plans\forum_plan_test.csv" --profile_dir "data\pw_profile" --sleep 2.5 --jitter 2.0

python .\step2b_parse_threads_multi.py --glob "$run\html\forum\forum*.html" --out "$run\jsonl\threads.jsonl"

python .\step4c_generate_download_plan.py --threads "$run\jsonl\threads.jsonl" --limit_threads $limitThreads --cap_pages 1 --if_missing_p1 only_p1 --outdir "$run\html\thread" --plan_csv "$run\plans\download_plan_p1.csv"
python .\step4d_playwright_save_html.py --plan "$run\plans\download_plan_p1.csv" --profile_dir "data\pw_profile" --sleep 3.5 --jitter 2.0

python .\step4c_generate_download_plan.py --threads "$run\jsonl\threads.jsonl" --limit_threads $limitThreads --cap_pages $capPages --if_missing_p1 cap --outdir "$run\html\thread" --plan_csv "$run\plans\download_plan_full.csv"
python .\step4d_playwright_save_html.py --plan "$run\plans\download_plan_full.csv" --profile_dir "data\pw_profile" --sleep 3.5 --jitter 2.0

python .\step5_generate_all_posts.py --plan "$run\plans\download_plan_full.csv" --out "$run\jsonl\all_posts.jsonl" --stop_on_verify
