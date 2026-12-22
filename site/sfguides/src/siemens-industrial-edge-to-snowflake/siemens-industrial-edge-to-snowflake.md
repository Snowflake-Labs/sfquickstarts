author: Dr. Michael Gerstlauer
id: siemens-industrial-edge-to-snowflake
summary: Stream shop floor data from Siemens Industrial Edge to Snowflake with the Snowflake connector, then build harmonized data layers for industrial analytics.
categories: snowflake-site:taxonomy/solution-center/certification/partner-solution
environments: web
language: en
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
heroButtonOverrideLabel: Learn More
heroButtonOverrideLink: https://www.snowflake.com/en/customers/all-customers/case-study/siemens-1/

# Siemens Industrial Edge to Snowflake
<!-- ------------------------ -->
## Detailed View of Snowflake / Siemens Industrial Edge: Leveraging Siemens Access to the Shopfloor

![quickstart reference architecture](assets/image.coreimg.svg)

Siemens Industrial Edge is an edge/on-prem platform, offering functionalities like edge device management and connectors. Connectors are deployed via a Siemens marketplace and centrally managed on the edge through the common configurator.

**2** - Common Configurator transfers data via the Snowflake connector that subscribes to topics and creates tags.

**3**  - Raw data landed in Snowflake

**4** - Build harmonized data layer, mapping time series, orders, bill of materials into a process digital twin.

**5** - Perform analytical operations on harmonized data layer.

<!-- ------------------------ -->
## Get Started

- [learn more](https://www.snowflake.com/en/customers/all-customers/case-study/siemens-1/)
- [download connector](https://www.dex.siemens.com/edge/build-your-solution/snowflake-connector?cclcl=en_US)
- [Download reference architecture](https://www.snowflake.com/content/dam/snowflake-site/general/diagrams/siemens-industrialedge-to-snowflake.pdf)
