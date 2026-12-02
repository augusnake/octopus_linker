

import sys
import configparser
import Log
import re
import os





def checkSectionConfig(iConfig, iSectionName):
  if iSectionName not in iConfig:
    return [[Log.level.ERROR, "[Config] Missing section '%s'" % (iSectionName)]]
  return []

def checkItemConfig(iConfig, iSectionName, iItemName):
  if iItemName not in iConfig[iSectionName]:
    return [[Log.level.ERROR, "[Config] Missing section '%s', item '%s'" % (iSectionName, iItemName)]]
  if iConfig[iSectionName][iItemName] == "":
    return [[Log.level.ERROR, "[Config] Missing section '%s', item '%s'" % (iSectionName, iItemName)]]
  return []

def checkPostgres(iConfig, iSectionName, iValidConfig):
  iValidConfig += checkSectionConfig(iConfig, iSectionName)
  iValidConfig += checkItemConfig(iConfig, iSectionName, "database")
  iValidConfig += checkItemConfig(iConfig, iSectionName, "user")
  iValidConfig += checkItemConfig(iConfig, iSectionName, "password")
  iValidConfig += checkItemConfig(iConfig, iSectionName, "host")
  iValidConfig += checkItemConfig(iConfig, iSectionName, "port")

def check(iConfig):
  aValidConfig = []
  aSectionName = "default"
  aValidConfig += checkSectionConfig(iConfig, aSectionName)
  aValidConfig += checkItemConfig(iConfig,aSectionName, "sleep_time_second")
  aValidConfig += checkItemConfig(iConfig,aSectionName, "log_directory")

  #aSectionName = "influx"
  #aValidConfig += checkSectionConfig(iConfig,aSectionName)
  #aValidConfig += checkItemConfig(iConfig, aSectionName, "url")
  #aValidConfig += checkItemConfig(iConfig, aSectionName, "token")
  #aValidConfig += checkItemConfig(iConfig, aSectionName, "org")

  checkPostgres(iConfig, 'postgres_db', aValidConfig)
  checkPostgres(iConfig, 'postgres_wh', aValidConfig)
  return aValidConfig

def fromEnv(iConfig):
  for aSection in iConfig:
    for aItem in iConfig[aSection]:
      for aEnv in re.findall(r"\${(\w+)}", iConfig[aSection][aItem]):
        if os.getenv(aEnv):
          iConfig[aSection][aItem] = iConfig[aSection][aItem].replace("${%s}" % aEnv, os.getenv(aEnv))
        else:
          iConfig[aSection][aItem] = ""


def init(iConfigPath):
  aConfig = configparser.ConfigParser()
  aConfig.read(iConfigPath)
  fromEnv(aConfig)
  return {"errors": check(aConfig), "object" : aConfig }