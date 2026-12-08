#!/bin/bash
# usage: mine.sh repo tag name startdate enddate keysfile subdir
repo=$1; tag=$2; name=$3; s=$4; e=$5; keys=$6; sub=${7:-src/main/java}
out=$HOME/work/out/$name; mkdir -p $out
cd $HOME/work/$repo || exit 1
git checkout -q --force $tag 2>&1 | tail -1
echo "$tag $(git log -1 --format=%H $tag)" > $out/commit.txt
find $sub -name "*.java" | sort > $out/main_files.txt
grep -rlE 'catch[[:space:]]*\(' $sub --include='*.java' | sort > $out/catch_files.txt
def=$(git symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null | sed 's#origin/##'); def=${def:-master}
if [ -s "$keys" ]; then
  PAT="($(paste -sd'|' $keys))([^0-9]|\$)"
  git log origin/$def --since=$s --until=$e --no-merges -E --grep="$PAT" --name-only --pretty=format: -- $sub | grep '\.java$' | sort -u > $out/fixed_files.txt
  git log origin/$def --since=$s --no-merges -E --grep="$PAT" --name-only --pretty=format: -- $sub | grep '\.java$' | sort -u > $out/fixed_files_nolimit.txt
  git log origin/$def --since=$s --until=$e --no-merges -E --grep="$PAT" --pretty=%H | wc -l > $out/n_fix_commits.txt
else : > $out/fixed_files.txt; : > $out/fixed_files_nolimit.txt; echo 0 > $out/n_fix_commits.txt; fi
cp $keys $out/bug_keys.txt 2>/dev/null
echo "$name main=$(wc -l < $out/main_files.txt|tr -d ' ') catch=$(wc -l < $out/catch_files.txt|tr -d ' ') keys=$(wc -l < $keys 2>/dev/null|tr -d ' ') fixcommits=$(tr -d ' ' < $out/n_fix_commits.txt) fixed=$(wc -l < $out/fixed_files.txt|tr -d ' ') overlap=$(comm -12 $out/catch_files.txt $out/fixed_files.txt|wc -l|tr -d ' ') overlap_nolimit=$(comm -12 $out/catch_files.txt $out/fixed_files_nolimit.txt|wc -l|tr -d ' ')"
