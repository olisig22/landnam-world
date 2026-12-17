<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
<xsl:output method="html" encoding="UTF-8"/>
<xsl:template match="/rss/channel">
<html lang="en"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title><xsl:value-of select="title"/></title>
<style>body{margin:0;background:#0b0d11;color:#e8ebf0;font:16px/1.55 system-ui,sans-serif}main{max-width:680px;margin:0 auto;padding:28px 18px}
h1{font-family:Georgia,serif;color:#e8b45a;font-size:24px;margin:0 0 6px}.box{background:#141922;border:1px solid #27303c;border-radius:12px;padding:14px 16px;margin:16px 0}
.dim{color:#8f99a8;font-size:14px}code{color:#e8b45a;word-break:break-all}a{color:#e8b45a}h2{font-size:17px;margin:0 0 4px}</style></head>
<body><main>
<h1><xsl:value-of select="title"/></h1>
<div class="box"><b>This is a news feed (RSS).</b> It is meant for a feed reader app such as Feedly, Inoreader or NetNewsWire, not for reading here.
Copy this address into your reader and new posts from Landnám come to you, with no account and no email:<br/><code>https://landnam.world/feed.xml</code>
<p class="dim">Prefer email or X? <a href="https://landnam.world/#follow">Get the weekly letter</a> or <a href="https://x.com/landnamworld">follow @landnamworld</a>.</p></div>
<xsl:for-each select="item"><div class="box"><h2><a href="{link}"><xsl:value-of select="title"/></a></h2>
<div class="dim"><xsl:value-of select="pubDate"/></div><p><xsl:value-of select="description"/></p></div></xsl:for-each>
<p class="dim"><a href="https://landnam.world/">← landnam.world</a></p>
</main></body></html>
</xsl:template>
</xsl:stylesheet>
