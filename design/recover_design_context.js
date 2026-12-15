return {project:await eda.dmt_Project.getCurrentProjectInfo(), document:await eda.dmt_SelectControl.getCurrentDocumentInfo(), pages:await eda.dmt_Schematic.getAllSchematicPagesInfo()};
