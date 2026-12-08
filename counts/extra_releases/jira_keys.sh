#!/bin/bash
# Downloads the JIRA bug keys for the six extra release windows (Lang, Codec, Compress).
# Run:  bash jira_keys.sh      (writes keys/*_bug_keys.txt; the committed copies are in each release folder)
cd "$(dirname "$0")" && mkdir -p keys
get() {  # name project start end
  curl -s -G "https://issues.apache.org/jira/rest/api/2/search" \
    --data-urlencode "jql=project = $2 AND issuetype = Bug AND resolution = Fixed AND created >= \"$3\" AND created <= \"$4\"" \
    --data-urlencode 'fields=key' --data-urlencode 'maxResults=1000' > keys/$1.json
  grep -o "\"key\":\"$2-[0-9]*\"" keys/$1.json | cut -d'"' -f4 | sort -u > keys/$1_bug_keys.txt
  echo "$1: $(wc -l < keys/$1_bug_keys.txt | tr -d ' ') bug keys"
}
get lang39    LANG     2019-04-10 2020-04-10
get lang312   LANG     2021-02-26 2022-02-26
get codec113  CODEC    2019-07-21 2020-07-21
get codec115  CODEC    2020-08-28 2021-08-28
get compress121 COMPRESS 2021-07-09 2022-07-09
get compress122 COMPRESS 2022-10-25 2023-10-25
